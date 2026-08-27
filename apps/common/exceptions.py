from rest_framework.views import exception_handler
from rest_framework.response import Response
from rest_framework import status
from django.db import IntegrityError


def extract_error_code(exc):
    """
    Extracts the machine-readable error code from DRF APIExceptions,
    ErrorDetail objects, or nested validation dicts/lists.
    Generic field errors (required, invalid, invalid_choice, etc.) map to 'validation_error'.
    """
    raw_code = None
    if hasattr(exc, 'detail'):
        detail = exc.detail
        if hasattr(detail, 'code') and detail.code:
            raw_code = str(detail.code)
        elif isinstance(detail, dict):
            if 'code' in detail and isinstance(detail['code'], str):
                raw_code = str(detail['code'])
            else:
                for val in detail.values():
                    if isinstance(val, list) and len(val) > 0 and hasattr(val[0], 'code') and val[0].code:
                        raw_code = str(val[0].code)
                        break
                    elif hasattr(val, 'code') and val.code:
                        raw_code = str(val.code)
                        break
        elif isinstance(detail, list) and len(detail) > 0:
            if hasattr(detail[0], 'code') and detail[0].code:
                raw_code = str(detail[0].code)

    if not raw_code and hasattr(exc, 'code') and exc.code:
        raw_code = str(exc.code)

    if not raw_code:
        raw_code = str(getattr(exc, 'default_code', 'validation_error'))

    if raw_code in ('invalid', 'invalid_choice', 'required', 'blank', 'null', 'error'):
        return 'validation_error'

    return raw_code


def custom_exception_handler(exc, context):
    """
    Global exception handler that returns all error responses in a uniform format:
    {"detail": "Descriptive message", "code": "error_code"}
    """
    response = exception_handler(exc, context)

    if response is not None:
        error_code = extract_error_code(exc)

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
        elif isinstance(detail_data, list):
            detail_msg = "; ".join([str(m) for m in detail_data])
        else:
            detail_msg = str(detail_data)

        response.data = {
            'detail': detail_msg,
            'code': error_code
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
