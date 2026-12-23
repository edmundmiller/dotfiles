# Pi Roam Native

A private, initial desktop slice built with `@just-be/effect-rune` 0.3.0 and
Effect 4.2.0. Rune draws the UI natively; this is not a browser wrapper.

Implemented: real local Pi server inventory, refresh, visible backend errors,
and opening the existing Roam workspace. Conversations remain in the web UI;
there is no native chat composer, session transport or provider sign-in yet.
The app never requests owner links or reads browser credentials.

```sh
npm ci --ignore-scripts
npm run check
npm test
npm start
```

The npm lock includes the platform-specific prebuilt Rune runner. On Meshify,
the Omarchy recovery manifest installs the **Pi Roam Native** desktop entry and
launcher. That launcher uses this checkout's project and the existing
`pi-roam` / `pi-roam-desktop` commands. No global npm install is needed.

The CLI JSON is schema-decoded at the boundary. Unknown private fields, such as
data directory paths, are discarded rather than shown. Failed refreshes clear
stale server cards. Opening the workspace uses the existing launcher and normal
browser sign-in; no authentication token is sent in process arguments.

To roll back the preview, close its window and remove its desktop entry and
launcher. Leave Roam's server, data and browser sign-ins alone. No public release
or automatic startup of the native preview is configured.
