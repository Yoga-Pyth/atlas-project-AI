# Atlas Copilot

Atlas Copilot is a FastAPI and React application for ingesting support knowledge and generating structured ticket summaries.

## Frontend Development

The frontend UI was implemented in React and TypeScript with reusable components, API integration, Vitest tests, and a production build.

Run the frontend:

```powershell
cd src/frontend
npm install
npm run dev
```

Build and preview the production frontend:

```powershell
npm run build
npm run preview -- --host localhost --port 4173
```

Run the UI tests:

```powershell
npm run test
```

The test suite verifies shared components including `Badge`, `Card`, `Modal`, `Toast`, `Skeleton`, `EmptyState`, and `MessageBubble`.

## Implementation Areas

- Maintained a Vite + React + TypeScript scaffold with build, development, preview, and Vitest scripts.
- Provided reusable UI components for buttons, badges, cards, modals, toasts, skeletons, empty states, and message bubbles.
- Added shared design tokens in `src/styles/tokens.css` for colors, spacing, typography, surfaces, and border radii.
- Applied tokens through the application layout and global shell for a consistent responsive workspace.
- Next improvement: expand dashboard, API service, loading/error state, and navigation test coverage.

## Development Run Summary

The following commands were run during frontend development:

```powershell
cd src/frontend
npm install
npm run dev -- --host localhost
npm run test
npm run build
npm run preview -- --host localhost --port 4173
```

- `npm run dev -- --host localhost` started the Vite development server at `http://localhost:5173/`.
- `npm run test` passed one test file containing 9 UI component tests.
- `npm run build` completed successfully and generated the `dist/` directory.
- `npm run preview -- --host localhost --port 4173` is the command for serving the production build locally.
- The API client uses `http://localhost:8000` by default, with `VITE_API_BASE_URL` available as an override.
- A React Router audit update is available through a breaking 7.x upgrade; it was not applied automatically.
