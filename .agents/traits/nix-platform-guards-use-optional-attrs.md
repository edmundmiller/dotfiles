---
name: nix-platform-guards-use-optional-attrs
subject: Conditions in Nix modules that hide or add configuration by platform
  (NixOS vs Darwin) or by config values.
requirement: Guard platform-specific configuration with `optionalAttrs` on a
  platform check (such as `isDarwin` or `!isDarwin`), not `mkIf`. Use `mkIf` for
  conditions that read `config` values (such as `cfg.enable` or `cfg.flavor`);
  when both apply, nest `mkIf` for the config check inside `optionalAttrs` for
  the platform check. Never read `config` in an `optionalAttrs` condition or in
  an option default.
applicability: Applies to NixOS, nix-darwin, and home-manager modules shared
  across platforms. Does not apply to conditions that only switch package lists
  or values whose option paths exist on every platform.
purpose: "`mkIf` still exposes its option paths to every platform, so a Darwin
  build fails on NixOS-only options, while reading `config` at
  attribute-construction time causes infinite recursion."
---

Source: `.agents/skills/nix-platform-specific-options/SKILL.md`.

```nix
# Wrong: Darwin still sees users.defaultUserShell
config = mkIf (!isDarwin) { users.defaultUserShell = pkgs.zsh; };

# Right
config = optionalAttrs (!isDarwin) { users.defaultUserShell = pkgs.zsh; };

# Platform check eagerly, config check lazily
(optionalAttrs isDarwin (mkIf (cfg.flavor == "personal") {
  services.onepassword-secrets.enable = true;
}))
```
