
import os
import json
from pathlib import Path

from firebase_admin import auth
import firebase_admin
from firebase_admin import credentials
from django.conf import settings


def get_firebase_app():

    try:
        return firebase_admin.get_app()

    except ValueError:
        service_account_json = os.getenv(
            'FIREBASE_SERVICE_ACCOUNT_JSON'
        )

        if service_account_json:
            credential_data = json.loads(
                service_account_json
            )
            cred = credentials.Certificate(
                credential_data
            )

        else:
            credential_path = os.getenv(
                'FIREBASE_SERVICE_ACCOUNT_PATH'
            )

            if not credential_path:
                raise RuntimeError(
                    'Firebase service account is not configured.'
                )

            path = Path(credential_path)

            if not path.is_absolute():
                path = settings.BASE_DIR / path

            cred = credentials.Certificate(str(path))

        return firebase_admin.initialize_app(cred)




def verify_firebase_token(id_token):
    app = get_firebase_app()

    return auth.verify_id_token(
        id_token,
        app=app
    )


def check_firebase_email(email):
    app = get_firebase_app()

    user = auth.get_user_by_email(
        email,
        app=app
    )

    return {
        'email': user.email,
        'email_verified': user.email_verified,
        'uid': user.uid,
    }