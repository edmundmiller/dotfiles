# LubeLogger

Agenix `lubelogger-env.age` must be owned by `lubelogger`, not `emiller`.
Credentials are referenced by `Private/LubeLogger` in 1Password;
`LUBELOGGER_ALLOWED_USERS` is colon-separated `username:password`.

Run `hey check modules/services/lubelogger` for option, secret-owner, or registry
changes. After deployment, verify the unit and private endpoint without printing
the environment file or dashboard credentials.
