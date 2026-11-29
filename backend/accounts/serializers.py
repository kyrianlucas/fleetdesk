"""
Serializers turn User objects into JSON (and JSON back into Users).
"""
from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import User


class MeSerializer(serializers.ModelSerializer):
    """What a logged-in user sees about themselves. They cannot change their own role."""

    class Meta:
        model = User
        fields = ["id", "username", "email", "first_name", "last_name", "role"]
        read_only_fields = fields


class UserSerializer(serializers.ModelSerializer):
    """Used by admins to create and manage accounts."""

    # write_only: the password can be sent in, but is never sent back out.
    password = serializers.CharField(
        write_only=True, required=False, style={"input_type": "password"}
    )

    class Meta:
        model = User
        fields = [
            "id", "username", "email", "first_name", "last_name", "role", "is_active", "password",
        ]
        read_only_fields = ["id"]

    def validate_password(self, value):
        validate_password(value)  # Django's rules: length, not too common, not all numbers...
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError({"password": "A password is required for new users."})
        return attrs

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)  # stores a salted hash, never the plain text
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for field, value in validated_data.items():
            setattr(instance, field, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance
