from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from django.db import IntegrityError


def custom_exception_handler(exc, context):
    """
    Global exception handler that returns all error responses in a uniform format:
    {"detail": "Descriptive message", "code": "error_code"}
    """
    response = exception_handler(exc, context)

    if response is not None:
        error_code = getattr(exc, 'default_code', 'error')

        # Check if error_code is customized on exception instance
        if hasattr(exc, 'detail') and isinstance(exc.detail, dict) and 'code' in exc.detail:
            error_code = exc.detail['code']
        elif hasattr(exc, 'code') and exc.code:
            error_code = exc.code

        if error_code in ('invalid', 'error'):
            error_code = 'validation_error'


        detail_data = response.data
        if isinstance(detail_data, dict):
            if 'detail' in detail_data and isinstance(detail_data['detail'], (str, list)):
                if isinstance(detail_data['detail'], list):
                    detail_msg = "; ".join([str(m) for m in detail_data['detail']])
                else:
                    detail_msg = str(detail_data['detail'])
            else:
                errors = []
                for field, msgs in detail_data.items():
                    if isinstance(msgs, list):
                        msg_str = " ".join([str(m) for m in msgs])
                    else:
                        msg_str = str(msgs)
                    if field != 'non_field_errors':
                        errors.append(f"{field}: {msg_str}")
                    else:
                        errors.append(msg_str)
                detail_msg = "; ".join(errors) if errors else "Invalid input."
                if error_code == 'error':
                    error_code = 'validation_error'
        elif isinstance(detail_data, list):
            detail_msg = "; ".join([str(m) for m in detail_data])
            if error_code == 'error':
                error_code = 'validation_error'
        else:
            detail_msg = str(detail_data)

        response.data = {
            'detail': detail_msg,
            'code': str(error_code)
        }
        return response

    if isinstance(exc, IntegrityError):
        return Response(
            {
                'detail': 'A database integrity constraint was violated.',
                'code': 'integrity_error'
            },
            status=status.HTTP_400_BAD_REQUEST
        )

    return None
