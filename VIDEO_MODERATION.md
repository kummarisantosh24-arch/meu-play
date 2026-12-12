# Video moderation setup

Meu Tube requires a signed-in account to upload. Uploads stay private and
unpublished while Google checks the video for explicit content. Custom
thumbnails are checked separately with Google Cloud Vision SafeSearch.
Unverified uploads are not published. A high-confidence adult-content result
removes the upload and adds a strike; the third strike blocks the account and
removes its published videos.

## Render configuration

The Render blueprint enables the moderation worker and prompts for two
environment values:

- `MEUTUBE_MODERATION_BUCKET`: name of a private Google Cloud Storage bucket
  used temporarily for video scans.
- `GOOGLE_APPLICATION_CREDENTIALS_JSON`: the JSON contents of a Google Cloud
  service-account key. Do not commit this key.

After deploying the blueprint, open the `meu-tube` web service in Render,
choose **Environment**, and confirm both values are present and non-empty.
The bucket value must be the bucket name only. The credentials value must be
the complete service-account JSON, stored as a secret environment variable.
If either value or the required permissions are missing, uploads are rejected
before saving or publishing; the application does not bypass safety review.

The service-account key must include `project_id`; otherwise set
`GOOGLE_CLOUD_PROJECT` to the billing project ID. Grant the service account
permission to use the project for API calls, in addition to the API and bucket
permissions below.

Enable the Cloud Video Intelligence, Cloud Vision, and Cloud Storage APIs in
the Google Cloud project. Grant the service account permission to call the
moderation APIs and create/read/delete objects in the bucket. Grant the Video
Intelligence service agent access to read staged objects. Configure a bucket
lifecycle rule to delete objects under `pending/` after one day as a cleanup
safeguard for service interruptions.

The application deletes staged objects after review. Google Cloud processing
and temporary storage may incur charges, and uploaded media is sent to Google
for review. Detection is automated and can make mistakes; the app counts only
`LIKELY` and `VERY_LIKELY` video labels and `LIKELY` or `VERY_LIKELY` adult
thumbnail labels as strikes. Video Intelligence checks visual frames, not
spoken audio.

## Uploading from a device

The standard, creator, and Mini Videos upload forms allow selecting up to 10
videos from the browser's file picker, with a 500 MB total request limit. The
upload button opens the device's native picker; Gallery, Photos, Videos, Files,
Drive, and other cloud providers are available only when supported by the
device and browser. Meu Tube does not directly integrate with the Google Drive
API. If Drive is not offered by the picker, download the video to the device
before selecting it. Each selected video receives a separate safety review,
and its filename is added to the shared title.
