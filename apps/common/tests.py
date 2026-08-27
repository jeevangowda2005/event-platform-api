from rest_framework.test import APITestCase
from rest_framework.exceptions import ValidationError, PermissionDenied
from apps.common.exceptions import custom_exception_handler
from rest_framework.response import Response


class ExceptionHandlerTests(APITestCase):
    def test_validation_error_formatting(self):
        exc = ValidationError({"email": ["This field is required."]})
        response = custom_exception_handler(exc, {})
        self.assertIsNotNone(response)
        self.assertEqual(response.data['code'], 'validation_error')
        self.assertIn('email: This field is required.', response.data['detail'])

    def test_permission_denied_formatting(self):
        exc = PermissionDenied("You do not have permission.")
        response = custom_exception_handler(exc, {})
        self.assertIsNotNone(response)
        self.assertEqual(response.data['code'], 'permission_denied')
        self.assertEqual(response.data['detail'], 'You do not have permission.')
