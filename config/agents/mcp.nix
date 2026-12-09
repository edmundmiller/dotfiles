# Prefer hosted HTTP servers: stdio servers start one process per agent session.
{ lib, pkgs }:
{
  # GITHUB_PAT comes from `gh auth token` in the login environment.
  github = {
    url = lib.mkDefault "https://api.githubcopilot.com/mcp/";
    bearerTokenEnv = lib.mkDefault "GITHUB_PAT";
    # App-launched Claude (T3, desktop) never sees the login environment.
    bearerTokenCommand = lib.mkDefault "${lib.getExe pkgs.gh} auth token";
  };
  browse = {
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault "${pkgs.my.opencode-browse}/bin/browse";
    args = lib.mkDefault [ "mcp" ];
  };
  bypane = {
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault (lib.getExe pkgs.my.bypane);
    args = lib.mkDefault [ "mcp" ];
    excludeAgents = lib.mkDefault [
      "claude"
      "codex"
      "opencode"
      "amp"
    ];
  };
  # Read-only access to meetings Hex recorded on this machine; needs modules.desktop.apps.hex.
  hex = {
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault "/run/current-system/sw/bin/hex";
    args = lib.mkDefault [ "mcp" ];
  };
  linear.url = lib.mkDefault "https://mcp.linear.app/mcp";
  notion = {
    url = lib.mkDefault "https://mcp.notion.com/mcp";
    excludeAgents = lib.mkDefault [ "amp" ];
  };
  seqera.url = lib.mkDefault "https://mcp.seqera.io/mcp";
  superlogical.url = lib.mkDefault "https://www.superlogical.com/rex/community-mcp";
  openaiDeveloperDocs.url = lib.mkDefault "https://developers.openai.com/mcp";
  # Rex SDK tools for Claude's Code Mode (tools.mcp__rex__rex_search); Pi loads them natively.
  rex = {
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault (lib.getExe pkgs.nodejs_24);
    args = lib.mkDefault [ "${./rex-codemode-mcp.mjs}" ];
    excludeAgents = lib.mkDefault [
      "pi"
      "codex"
      "opencode"
      "amp"
    ];
  };
  # Structural code search for Pi's codemode; other agents run the ast-grep CLI.
  ast-grep = {
    enable = lib.mkDefault true;
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault "${pkgs.uv}/bin/uvx";
    args = lib.mkDefault [
      "--from"
      "git+https://github.com/ast-grep/ast-grep-mcp@51d5a23f025c73c02032a98748dc06942548c5e1"
      "ast-grep-server"
    ];
    env.AST_GREP_PATH = lib.mkDefault (lib.getExe pkgs.ast-grep);
    excludeAgents = lib.mkDefault [
      "claude"
      "codex"
      "opencode"
      "amp"
    ];
  };
  homeassistant = {
    url = lib.mkDefault "https://homeassistant.cinnamon-rooster.ts.net/api/mcp";
    bearerTokenEnv = lib.mkDefault "HASS_TOKEN";
  };
}
