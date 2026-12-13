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
