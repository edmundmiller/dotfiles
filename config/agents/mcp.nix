# Prefer hosted HTTP servers: stdio servers start one process per agent session.
{ lib, pkgs }:
{
  # Agent launchers set GITHUB_PAT from `gh auth token` (modules/agents/_github-pat.nix).
  github = {
    url = lib.mkDefault "https://api.githubcopilot.com/mcp/";
    # Amp already provides GitHub; other runtimes still use this adapter.
    excludeAgents = lib.mkDefault [ "amp" ];
    bearerTokenEnv = lib.mkDefault "GITHUB_PAT";
    # App-launched Claude (T3, desktop) never sees the login environment.
    bearerTokenCommand = lib.mkDefault "${lib.getExe pkgs.gh} auth token";
    # New repositories and forks are rare; create them deliberately with gh.
    denyTools = lib.mkDefault [
      "create_repository"
      "fork_repository"
    ];
  };
  browse = {
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault "${pkgs.my.opencode-browse}/bin/browse";
    args = lib.mkDefault [ "mcp" ];
    excludeAgents = lib.mkDefault [
      "claude"
      "codex"
      "amp"
    ];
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
  # Stdio is Darkline's only transport; it sandbox calls to the client's roots
  # unless --allow-any-path is passed, which this entry never does.
  darkline = {
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault (lib.getExe pkgs.my.darkline);
    args = lib.mkDefault [ "mcp" ];
    description = lib.mkDefault "Local PDFs through Darkline: inspect, search, OCR, render, fill forms and edit pages.";
  };
  amp = {
    url = lib.mkDefault "https://ampcode.com/mcp";
    excludeAgents = lib.mkDefault [ "amp" ];
  };
  exa = {
    url = lib.mkDefault "https://mcp.exa.ai/mcp?tools=web_search_exa,web_fetch_exa";
    excludeAgents = lib.mkDefault [ "amp" ];
  };
  notion = {
    url = lib.mkDefault "https://mcp.notion.com/mcp";
    excludeAgents = lib.mkDefault [ "amp" ];
  };
  openrouter = {
    url = lib.mkDefault "https://mcp.openrouter.ai/mcp";
    excludeAgents = lib.mkDefault [ "amp" ];
  };
  snipd = {
    url = lib.mkDefault "https://mcp.snipd.com/mcp";
    excludeAgents = lib.mkDefault [ "amp" ];
  };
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
}
// lib.optionalAttrs (pkgs.stdenv.hostPlatform.system == "aarch64-darwin") {
  napkin = {
    enable = lib.mkDefault true;
    transport = lib.mkDefault "stdio";
    command = lib.mkDefault (lib.getExe pkgs.my.napkin-canvas);
    args = lib.mkDefault [ "mcp" ];
    description = lib.mkDefault "Inspect, render and edit HTML artboards on the open Napkin Canvas board.";
  };
}
