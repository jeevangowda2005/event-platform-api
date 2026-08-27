from rest_framework import serializers
from rest_framework.exceptions import ValidationError, AuthenticationFailed
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from apps.accounts.models import Profile, Role


class SignupSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)
    role = serializers.ChoiceField(choices=Role.choices)

    def validate_username(self, value):
        raise ValidationError("Username is not accepted in signup requests.", code="username_not_accepted")

    def validate_email(self, value):
        normalized_email = value.strip().lower()
        if User.objects.filter(username=normalized_email).exists():
            raise ValidationError("User with this email already exists.", code="duplicate_email")
        return normalized_email

    def validate_password(self, value):
        try:
            validate_password(value)
        except DjangoValidationError as exc:
            raise ValidationError(list(exc.messages), code="weak_password")
        return value

    def to_internal_value(self, data):
        if 'username' in data:
            raise ValidationError({"username": ["Username is not accepted in signup requests."]}, code="username_not_accepted")
        return super().to_internal_value(data)

    def create(self, validated_data):
        normalized_email = validated_data['email']
        password = validated_data['password']
        role = validated_data['role']

        try:
            with transaction.atomic():
                user = User.objects.create_user(
                    username=normalized_email,
                    email=normalized_email,
                    password=password
                )
                Profile.objects.create(
                    user=user,
                    role=role,
                    is_verified=False
                )
                return user
        except IntegrityError:
            raise ValidationError({"email": ["User with this email already exists."]}, code="duplicate_email")


class VerifyEmailSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.CharField(max_length=6, min_length=6)

    def validate_email(self, value):
        return value.strip().lower()


class ResendOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        return value.strip().lower()


class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate_email(self, value):
        return value.strip().lower()

    def validate(self, attrs):
        email = attrs.get('email')
        password = attrs.get('password')

        user = User.objects.filter(username=email).first()
        if not user or not user.check_password(password):
            raise AuthenticationFailed("Invalid email or password.", code="invalid_credentials")

        if not hasattr(user, 'profile') or not user.profile.is_verified:
            raise AuthenticationFailed("Email is not verified. Please verify your email first.", code="account_unverified")

        attrs['user'] = user
        return attrs
