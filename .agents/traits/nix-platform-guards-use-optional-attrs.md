---
name: nix-platform-guards-use-optional-attrs
subject: Conditions in Nix modules that hide or add configuration by platform
  (NixOS vs Darwin) or by config values.
requirement: When a platform check (such as `isDarwin` or `!isDarwin`) guards
  configuration that sets options existing on only one platform, use
  `optionalAttrs`, not `mkIf`. Use `mkIf` for conditions that read `config`
  values (such as `cfg.enable` or `cfg.flavor`); when both apply, nest `mkIf`
  for the config check inside `optionalAttrs` for the platform check. Never read
  `config` in an `optionalAttrs` condition or in an option default.
applicability: "Applies to NixOS, nix-darwin, and home-manager modules shared
  across platforms, such as system-level `users.defaultUserShell`, `systemd.*`,
  or `boot.*` under `mkIf (!isDarwin)`. Does not apply when every option path in
  the guarded block exists on both platforms: home-manager options under
  `home-manager.users.<name>` (such as `programs.*`, `home.*`, or `xdg.*`) exist
  on NixOS and Darwin, so `mkIf (!isDarwin)` around them is fine. Also does not
  apply to conditions that only switch package lists or values."
purpose: "`mkIf` still exposes its option paths to every platform, so a Darwin
  build fails on NixOS-only options, while reading `config` at
  attribute-construction time causes infinite recursion."
---

Source: `.agents/skills/nix-platform-specific-options/SKILL.md`. The `nix-darwin-mkif-option` ast-grep advisory rule enforces the syntactic subset.

```nix
# Wrong: Darwin still sees users.defaultUserShell
config = mkIf (!isDarwin) { users.defaultUserShell = pkgs.zsh; };

# Right
config = optionalAttrs (!isDarwin) { users.defaultUserShell = pkgs.zsh; };

# Fine: home-manager options exist on both platforms
(mkIf (!isDarwin) {
  home-manager.users.${config.user.name}.programs.zed-editor.enable = true;
})

# Platform check eagerly, config check lazily
(optionalAttrs isDarwin (mkIf (cfg.flavor == "personal") {
  services.onepassword-secrets.enable = true;
}))
```
