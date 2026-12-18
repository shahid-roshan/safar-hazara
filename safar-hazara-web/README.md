# Safar Hazara — Web (Angular)

Frontend for Safar Hazara, a tourism management, travel planning and tourist
facilitation platform for Hazara Division, Khyber Pakhtunkhwa. The project
overview, architecture and defence notes live in the repository root
[`README.md`](../README.md) and [`docs/`](../docs/).

## Run locally

Start the backend first (see the root README), then:

```bash
npm install
npm start          # http://localhost:4200
```

On `localhost` the app talks to the local backend at `http://localhost:8000`;
on any other host it uses the live API. The switch is in
`src/app/config.ts` — local development never touches the live database.

## Build and test

```bash
npm run build      # production build into dist/safar-hazara-web/browser
npm test           # Vitest unit tests
```

Deployment is Netlify (`netlify.toml`): every push to `main` rebuilds and
publishes the site at https://safar-hazara.netlify.app.
