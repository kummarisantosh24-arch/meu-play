# Meu Play for Android

This Android app opens the deployed Meu Play website in a WebView. Sign-in cookies and browser storage stay on the device so sessions can persist between launches. The app also supports the site's file uploads and routes HTTPS downloads to Android's Downloads folder.

## Build the debug APK

1. Install Android Studio with Android SDK Platform 35 and a Java 17 runtime.
2. Open this `android` folder in Android Studio and allow Gradle sync to finish.
3. Select **Build > Build App Bundle(s) / APK(s) > Build APK(s)**.

The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`.

The app loads `https://meu-tube.onrender.com/`. Change `START_URL` and `SITE_HOST` in `app/src/main/java/com/meutube/app/MainActivity.java` if the production site uses another host.
