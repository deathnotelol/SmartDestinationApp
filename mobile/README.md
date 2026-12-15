# SmartDestination Android App

React Native + Expo client for the existing SmartDestination FastAPI backend.

## Local development
```bash
cd mobile
npm install
npx expo start
```

Set EXPO_PUBLIC_API_BASE_URL if using a non-production API. The default API is https://app.moha.gov.mm.

## Android APK
GitHub Actions builds a signed-by-Android-debug-keystore installable APK for testing and publishes it as a GitHub Release asset when a tag matching android-v* is pushed. This first distribution is a test/beta build; configure a private release signing keystore and secrets before Play Store or public production distribution.

## Current app scope
- Destination search and AI recommendations
- AI itinerary generation
- Hotel and restaurant directory lookup for generated trips
- Login, registration and secure token storage

The mobile app calls the existing API and does not create a second database.
