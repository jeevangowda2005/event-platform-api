from rest_framework import status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import AllowAny
from rest_framework_simplejwt.tokens import RefreshToken
from django.contrib.auth.models import User
from apps.accounts.serializers import (
    SignupSerializer,
    VerifyEmailSerializer,
    ResendOTPSerializer,
    LoginSerializer
)
from apps.accounts.services import issue_and_send_otp, verify_user_otp


class SignupView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = SignupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        # Generate and dispatch OTP
        issue_and_send_otp(user)

        return Response(
            {
                "detail": "User registered successfully. An OTP has been sent to your email.",
                "code": "user_registered"
            },
            status=status.HTTP_201_CREATED
        )


class VerifyEmailView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = VerifyEmailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        otp_code = serializer.validated_data['otp']

        user = User.objects.filter(username=email).first()
        if not user:
            return Response(
                {"detail": "Invalid OTP code provided.", "code": "otp_invalid"},
                status=status.HTTP_400_BAD_REQUEST
            )

        if hasattr(user, 'profile') and user.profile.is_verified:
            return Response(
                {"detail": "User is already verified.", "code": "already_verified"},
                status=status.HTTP_200_OK
            )

        is_success, detail_msg, error_code = verify_user_otp(user, otp_code)
        if not is_success:
            return Response(
                {"detail": detail_msg, "code": error_code},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {"detail": detail_msg, "code": error_code},
            status=status.HTTP_200_OK
        )


class ResendOTPView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = ResendOTPSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        user = User.objects.filter(username=email).first()

        # Prevent account enumeration if user does not exist
        if not user:
            return Response(
                {"detail": "If an unverified account exists, a new OTP has been sent.", "code": "otp_sent"},
                status=status.HTTP_200_OK
            )

        if hasattr(user, 'profile') and user.profile.is_verified:
            return Response(
                {"detail": "User is already verified.", "code": "already_verified"},
                status=status.HTTP_200_OK
            )

        try:
            issue_and_send_otp(user)
        except ValueError as exc:
            msg = exc.args[0] if exc.args else "Please wait before requesting a new OTP."
            code = exc.args[1] if len(exc.args) > 1 else "resend_cooldown"
            return Response(
                {"detail": msg, "code": code},
                status=status.HTTP_400_BAD_REQUEST
            )

        return Response(
            {"detail": "A new OTP has been sent to your email.", "code": "otp_sent"},
            status=status.HTTP_200_OK
        )


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request, *args, **kwargs):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = serializer.validated_data['user']
        refresh = RefreshToken.for_user(user)

        return Response(
            {
                "access": str(refresh.access_token),
                "refresh": str(refresh)
            },
            status=status.HTTP_200_OK
        )
