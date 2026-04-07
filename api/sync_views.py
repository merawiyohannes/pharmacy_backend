from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from django.utils import timezone
from django.db import transaction
from django.core.exceptions import ObjectDoesNotExist
from pharmacy.models import Medicine, Customer, Sale, SaleItem
from .serializers import MedicineSerializer, CustomerSerializer, SaleSerializer, SaleItemSerializer

# Map model names to their serializer and model class
MODEL_MAP = {
    'medicine': (Medicine, MedicineSerializer),
    'customer': (Customer, CustomerSerializer),
    'sale': (Sale, SaleSerializer),
    'saleitem': (SaleItem, SaleItemSerializer),
}

@api_view(['POST'])
@permission_classes([IsAuthenticated])
def sync_data(request):
    """
    Sync client data with server.
    Expected payload:
    {
        "last_sync": "2025-04-03T10:00:00Z" or null,
        "changes": [
            {"model": "medicine", "action": "create|update|delete", "data": {...}, "updated_at": "..."},
            ...
        ]
    }
    """
    last_sync = request.data.get('last_sync')
    changes = request.data.get('changes', [])

    # Process client changes (push)
    for change in changes:
        model_name = change.get('model')
        action = change.get('action')
        data = change.get('data')
        client_updated_at = change.get('updated_at')

        if model_name not in MODEL_MAP:
            continue

        model_class, serializer_class = MODEL_MAP[model_name]
        obj_id = data.get('id')

        try:
            if action == 'delete':
                obj = model_class.objects.get(id=obj_id)
                # Soft delete: set deleted_at (if field exists) or hard delete
                if hasattr(obj, 'deleted_at'):
                    obj.deleted_at = timezone.now()
                    obj.save()
                else:
                    obj.delete()
                continue

            # For create/update, use client's updated_at to resolve conflicts
            try:
                existing = model_class.objects.get(id=obj_id)
                # Server wins if its updated_at is newer
                if existing.updated_at and client_updated_at:
                    if existing.updated_at > timezone.datetime.fromisoformat(client_updated_at.replace('Z', '+00:00')):
                        continue  # skip, server version is newer
            except ObjectDoesNotExist:
                pass

            # Create or update
            serializer = serializer_class(data=data, instance=None if action == 'create' else existing)
            if serializer.is_valid():
                serializer.save()
            else:
                # Log error but continue
                print(f"Sync error: {serializer.errors}")
        except Exception as e:
            print(f"Sync error: {e}")

    # Pull server changes after last_sync
    pull_data = []
    for model_name, (model_class, serializer_class) in MODEL_MAP.items():
        queryset = model_class.objects.all()
        if last_sync:
            # Convert last_sync string to datetime
            last_sync_dt = timezone.datetime.fromisoformat(last_sync.replace('Z', '+00:00'))
            queryset = queryset.filter(updated_at__gt=last_sync_dt)
        # Include soft-deleted records? You may want to sync deletions as well.
        # We'll include them if they have deleted_at > last_sync.
        if hasattr(model_class, 'deleted_at'):
            deleted_qs = model_class.objects.filter(deleted_at__gt=last_sync_dt) if last_sync else model_class.objects.exclude(deleted_at=None)
            queryset = queryset.union(deleted_qs)

        serializer = serializer_class(queryset, many=True)
        pull_data.extend(serializer.data)

    # Update user's last_sync
    user = request.user
    user.last_sync = timezone.now()
    user.save(update_fields=['last_sync'])

    return Response({
        'new_last_sync': user.last_sync.isoformat(),
        'changes': pull_data
    })