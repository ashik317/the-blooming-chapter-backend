from rest_framework import generics
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser

from .permissions import IsStaff


class AdminListCreateView(generics.ListCreateAPIView):
    """Base for CRM list + create endpoints (multipart so images/PDFs can be uploaded)."""

    permission_classes = [IsStaff]
    parser_classes = [JSONParser, MultiPartParser, FormParser]


class AdminDetailView(generics.RetrieveUpdateDestroyAPIView):
    """Base for CRM retrieve / update / delete endpoints."""

    permission_classes = [IsStaff]
    parser_classes = [JSONParser, MultiPartParser, FormParser]
