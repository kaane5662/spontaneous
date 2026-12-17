# Frontend & User Experience

## Design System

Configured from `settings.json` in Tailwind CSS (`frontend/tailwind.config.ts`) and `globals.css`:
- Primary Accent: `#FF3EA5`
- Secondary Highlight: `#FFD1E8`
- Surface / Card: `#2B2B33`
- Muted Text / Borders: `#6F7280`
- Crisp White Text: `#FFFFFF`
- Background: `#18181D`

## Pages & Components

1. **Splash Screen (`SplashScreen.tsx`)**: Letter-by-letter Motion reveal animation for **Spontaneous** with skip option.
2. **Landing Page (`app/page.tsx`)**:
   - Location gate disabling discovery until GPS (or preview demo city) is available, with clear handling for denied location permissions.
   - Natural-language search bar, clickable suggested prompts, and CTA.
   - Transitions into `IngestionLoader.tsx` (`"Finding your next adventure"`) polling `GET /poll/{job_id}` every 2 seconds and supporting partial results.
3. **Places Page (`app/places/page.tsx`)**:
   - URL-synchronized filters (`urlFilters.ts`) for categories, price tiers, minimum rating, pagination, and 12 toggleable vibe sliders.
   - Responsive `PlaceCard` list synchronized on hover and click with `MapOverlay` (Leaflet dark-mode map showing places, user position, and approximate cell circles for social users).
   - `SocialPresencePanel` with opt-in toggle, WebSocket disconnect recovery banner, and block/report controls.
