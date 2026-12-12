import base64
import json
import logging
import os
from urllib.parse import quote


logger = logging.getLogger(__name__)
VIDEO_INTELLIGENCE_URL = "https://videointelligence.googleapis.com/v1"
VISION_URL = "https://vision.googleapis.com/v1"
GOOGLE_SCOPES = ["https://www.googleapis.com/auth/cloud-platform"]


class ModerationConfigurationError(RuntimeError):
    pass


def _google_credentials():
    credentials_json = os.environ.get(
        "GOOGLE_APPLICATION_CREDENTIALS_JSON"
    )

    try:
        if credentials_json:
            from google.oauth2 import service_account

            info = json.loads(credentials_json)
            return service_account.Credentials.from_service_account_info(
                info,
                scopes=GOOGLE_SCOPES,
            )

        import google.auth

        credentials, _project = google.auth.default(scopes=GOOGLE_SCOPES)
        return credentials
    except (ImportError, ValueError, OSError) as error:
        raise ModerationConfigurationError(
            "Google Cloud moderation credentials are unavailable."
        ) from error


def _moderation_bucket_name():
    bucket_name = os.environ.get("MEUTUBE_MODERATION_BUCKET", "").strip()
    if not bucket_name:
        raise ModerationConfigurationError(
            "MEUTUBE_MODERATION_BUCKET is not configured."
        )
    return bucket_name


def _google_project(credentials):
    project_id = (
        os.environ.get("GOOGLE_CLOUD_PROJECT")
        or getattr(credentials, "project_id", None)
        or getattr(credentials, "quota_project_id", None)
    )
    if not project_id:
        raise ModerationConfigurationError(
            "Set GOOGLE_CLOUD_PROJECT or include project_id in the service-account key."
        )
    return project_id


def _quota_project_header(credentials):
    return {"x-goog-user-project": _google_project(credentials)}


def upload_for_moderation(file_path, object_name):
    """Stage an upload in Cloud Storage and start explicit-content scanning."""
    try:
        from google.cloud import storage
        from google.auth.transport.requests import AuthorizedSession
    except ImportError as error:
        raise ModerationConfigurationError(
            "Install the Google Cloud moderation dependencies."
        ) from error

    credentials = _google_credentials()
    project_id = _google_project(credentials)
    bucket_name = _moderation_bucket_name()
    blob = storage.Client(
        project=project_id,
        credentials=credentials,
    ).bucket(
        bucket_name
    ).blob(object_name)

    try:
        blob.upload_from_filename(file_path)
        session = AuthorizedSession(credentials)
        response = session.post(
            f"{VIDEO_INTELLIGENCE_URL}/videos:annotate",
            headers=_quota_project_header(credentials),
            json={
                "inputUri": f"gs://{bucket_name}/{object_name}",
                "features": ["EXPLICIT_CONTENT_DETECTION"],
            },
            timeout=(10, 60),
        )
        response.raise_for_status()
        operation_name = response.json().get("name")
        if not operation_name:
            raise RuntimeError(
                "Google Video Intelligence returned no operation name."
            )
        return operation_name
    except Exception:
        try:
            blob.delete()
        except Exception:
            logger.exception(
                "Could not remove a staged video after scan submission failed."
            )
        raise


def thumbnail_contains_explicit_content(file_path):
    try:
        from google.auth.transport.requests import AuthorizedSession
    except ImportError as error:
        raise ModerationConfigurationError(
            "Install the Google Cloud moderation dependencies."
        ) from error

    credentials = _google_credentials()
    with open(file_path, "rb") as image_file:
        image_content = base64.b64encode(image_file.read()).decode("ascii")

    response = AuthorizedSession(credentials).post(
        f"{VISION_URL}/images:annotate",
        headers=_quota_project_header(credentials),
        json={
            "requests": [
                {
                    "image": {"content": image_content},
                    "features": [{"type": "SAFE_SEARCH_DETECTION"}],
                }
            ]
        },
        timeout=(10, 30),
    )
    response.raise_for_status()
    results = response.json().get("responses", [])
    if not results or "error" in results[0]:
        raise RuntimeError("Google Vision returned no safe-search result.")

    safe_search = results[0].get("safeSearchAnnotation")
    if not isinstance(safe_search, dict):
        raise RuntimeError("Google Vision returned no safe-search labels.")
    likelihood = safe_search.get("adult")
    if likelihood not in {
        "VERY_UNLIKELY",
        "UNLIKELY",
        "POSSIBLE",
        "LIKELY",
        "VERY_LIKELY",
    }:
        raise RuntimeError("Google Vision returned an unknown adult-content label.")
    return likelihood in {"LIKELY", "VERY_LIKELY"}


def get_moderation_operation(operation_name):
    try:
        from google.auth.transport.requests import AuthorizedSession
    except ImportError as error:
        raise ModerationConfigurationError(
            "Install the Google Cloud moderation dependencies."
        ) from error

    credentials = _google_credentials()
    response = AuthorizedSession(credentials).get(
        f"{VIDEO_INTELLIGENCE_URL}/{quote(operation_name, safe='/')}",
        headers=_quota_project_header(credentials),
        timeout=(10, 30),
    )
    response.raise_for_status()
    return response.json()


def delete_staged_video(object_name):
    try:
        from google.cloud import storage
    except ImportError as error:
        raise ModerationConfigurationError(
            "Install the Google Cloud moderation dependencies."
        ) from error

    credentials = _google_credentials()
    storage.Client(
        project=_google_project(credentials),
        credentials=credentials,
    ).bucket(
        _moderation_bucket_name()
    ).blob(object_name).delete()


def contains_explicit_content(operation_response):
    """Only high-confidence explicit-content labels count as a violation."""
    annotations = operation_response.get("annotationResults")
    if not isinstance(annotations, list) or not annotations:
        raise ValueError("Moderation response has no annotation results.")

    for annotation in annotations:
        explicit_annotation = annotation.get("explicitAnnotation")
        if not isinstance(explicit_annotation, dict):
            raise ValueError("Moderation response is missing explicit results.")

        for frame in explicit_annotation.get("frames", []):
            likelihood = frame.get("pornographyLikelihood")
            if likelihood not in {
                "UNKNOWN",
                "VERY_UNLIKELY",
                "UNLIKELY",
                "POSSIBLE",
                "LIKELY",
                "VERY_LIKELY",
            }:
                raise ValueError(
                    "Moderation returned an invalid explicit-content label."
                )
            if likelihood == "UNKNOWN":
                raise ValueError(
                    "Moderation returned an unknown explicit-content label."
                )
            if likelihood in {
                "LIKELY",
                "VERY_LIKELY",
            }:
                return True

    return False
