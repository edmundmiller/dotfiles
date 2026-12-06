---
name: nix-platform-guards-use-optional-attrs
subject: Platform conditions guarding option definitions in Nix modules
  evaluated by both NixOS and nix-darwin.
requirement: When a platform check such as `isDarwin` or `!isDarwin` guards
  configuration setting options that exist on only one platform, use
  `optionalAttrs`, not `mkIf`, for that platform check.
applicability: Applies to shared NixOS, nix-darwin, and home-manager modules.
  Excludes files listed in `nixosOnlyFiles` or `nixosOnlyDesktopDirs` in
  `default.nix`, and files named `*-nixos.nix`, because Darwin never evaluates
  them. Excludes conditions that only switch package lists or values. No
  `optionalAttrs` platform guard is required when every guarded option path
  exists on both platforms, including home-manager paths under
  `home-manager.users.<name>` such as `programs.*`, `home.*`, and `xdg.*`, and
  the cross-platform options `environment.systemPackages`, `system.activationScripts`,
  `programs._1password-gui`, and `launchd.*`.
purpose: "`mkIf` still exposes guarded option paths to module evaluation, so it
  cannot prevent Darwin failures caused by NixOS-only option definitions."
---

Source: `.agents/skills/nix-platform-specific-options/SKILL.md`. The `nix-darwin-mkif-option` ast-grep advisory rule enforces the syntactic subset.

A platform `optionalAttrs` may appear outside or inside a config-dependent `mkIf`: `isDarwin` comes from `specialArgs`, so the platform condition does not require reading `config`.

```nix
# Wrong in a shared module: Darwin still sees users.defaultUserShell
config = mkIf (!isDarwin) { users.defaultUserShell = pkgs.zsh; };

# Right
config = optionalAttrs (!isDarwin) { users.defaultUserShell = pkgs.zsh; };

# Also fine: platform optionalAttrs inside the enable check
config = mkIf cfg.enable (optionalAttrs (!isDarwin) {
  systemd.services.foo.enable = true;
});

# Fine: home-manager options exist on both platforms
(mkIf (!isDarwin) {
  home-manager.users.${config.user.name}.programs.zed-editor.enable = true;
})

# Also fine: platform check outside the config check
(optionalAttrs isDarwin (mkIf (cfg.flavor == "personal") {
  services.onepassword-secrets.enable = true;
}))
```
