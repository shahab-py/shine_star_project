from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, serializers
from rest_framework.permissions import BasePermission, IsAuthenticated
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.authtoken.serializers import AuthTokenSerializer

from .serializers import UserSerializer


class IsVerifiedUser(BasePermission):
    """
    فقط کاربران تأییدشده اجازه دسترسی دارند.
    """

    def has_permission(self, request, view):
        return (
            request.user
            and request.user.is_authenticated
            and request.user.is_verified
        )


class VerifiedAuthTokenSerializer(AuthTokenSerializer):
    """
    صدور توکن فقط برای کاربران تأییدشده.
    """

    def validate(self, attrs):
        data = super().validate(attrs)

        if not data["user"].is_verified:
            raise serializers.ValidationError(
                "ابتدا شماره موبایل خود را تأیید کنید."
            )

        return data


class UserProfileAPIView(APIView):
    permission_classes = [IsAuthenticated, IsVerifiedUser]

    def get(self, request):
        serializer = UserSerializer(request.user)
        return Response(serializer.data)

    def put(self, request):
        serializer = UserSerializer(
            request.user,
            data=request.data,
            partial=True
        )

        if serializer.is_valid():
            serializer.save()
            return Response(serializer.data)

        return Response(
            serializer.errors,
            status=status.HTTP_400_BAD_REQUEST
        )


class GetTokenAPIView(ObtainAuthToken):
    serializer_class = VerifiedAuthTokenSerializer