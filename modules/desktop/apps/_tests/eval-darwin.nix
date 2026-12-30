# Darwin hosts install Tinybar and provide Spaceman and Darkline to Home Manager's copyApps.
{
  macTraitorConfig,
  seqeratopConfig,
  pkgs,
}:
let
  inherit (builtins) filter isAttrs length;
  inherit (pkgs.lib)
    all
    any
    concatMapStrings
    escapeShellArg
    findFirst
    getName
    hasInfix
    splitString
    ;

  personal = macTraitorConfig.config;
  work = seqeratopConfig.config;

  spacemanPackage =
    findFirst (package: (package.pname or "") == "spaceman")
      (throw "MacTraitor-Pro must provide Spaceman through Home Manager")
      personal.home-manager.users.${personal.user.name}.home.packages;

  tinybarCask = "thiloreintjes/tinybar/tinybar";
  tinybarTap = "thiloreintjes/tinybar";

  itemName = item: if isAttrs item then (item.name or "") else item;
  hasCask = name: host: any (cask: itemName cask == name) (host.homebrew.casks or [ ]);
  matchingTaps = name: host: filter (tap: itemName tap == name) (host.homebrew.taps or [ ]);
  brewfileLines = host: splitString "\n" (host.homebrew.brewfile or "");
  brewfileLine = needle: host: findFirst (line: hasInfix needle line) "" (brewfileLines host);

  hostAssertions = host: name: [
    {
      test = host.modules.desktop.apps.spaceman.enable or false;
      msg = "${name} must enable Spaceman";
    }
    {
      test = any (
        package: (package.pname or "") == "spaceman"
      ) host.home-manager.users.${host.user.name}.home.packages;
      msg = "${name} must install Spaceman through Home Manager so copyApps provides the startup bundle";
    }
    {
      test = host.modules.desktop.apps.tinybar.enable or false;
      msg = "${name} must enable the Tinybar module";
    }
    {
      test = hasCask tinybarCask host;
      msg = "${name} must declare the Tinybar Homebrew cask";
    }
    {
      test =
        let
          taps = matchingTaps tinybarTap host;
        in
        length taps == 1 && (builtins.head taps).trusted or false;
      msg = "${name} must trust the thiloreintjes/tinybar tap";
    }
    {
      test =
        !(any (cask: itemName cask == tinybarCask && isAttrs cask && (cask.greedy or null) == true) (
          host.homebrew.casks or [ ]
        ));
      msg = "${name} must not mark Tinybar greedy, so activation does not upgrade it";
    }
    {
      test = brewfileLine tinybarCask host == ''cask "${tinybarCask}", trusted: true'';
      msg = "${name} Brewfile must list Tinybar without a greedy upgrade";
    }
    {
      test = brewfileLine tinybarTap host == ''tap "${tinybarTap}", trusted: true'';
      msg = "${name} Brewfile must tap thiloreintjes/tinybar as trusted";
    }
    {
      test = (host.homebrew.onActivation.cleanup or "none") == "none";
      msg = "${name} must leave Homebrew cleanup off so activation does not uninstall casks";
    }
    {
      test = !(host.homebrew.onActivation.upgrade or false);
      msg = "${name} must pass brew bundle --no-upgrade so activation leaves Tinybar's popover updates alone";
    }
    {
      test = host.nix-homebrew.mutableTaps or false;
      msg = "${name} must keep Homebrew taps mutable so Tinybar can upgrade its own tap";
    }
    {
      test = any (
        package: (package.pname or "") == "darkline"
      ) host.home-manager.users.${host.user.name}.home.packages;
      msg = "${name} must install Darkline so copyApps provides the PDF app and agents get the CLI";
    }
    {
      test = host.modules.agents.mcp.servers.darkline.enable or false;
      msg = "${name} must enable the Darkline MCP server for its agents";
    }
    {
      test =
        all
          (
            pname:
            any (package: getName package == pname) host.home-manager.users.${host.user.name}.home.packages
          )
          [
            "bend"
            "blood"
            "callstack-diff"
            "coding-agent"
            "darkline"
            "fx"
            "napkin-canvas"
            "sgrep"
          ];
      msg = "${name} must install the agents toolbelt through the quoted \"user.packages\" sink";
    }
  ];

  assertions =
    (hostAssertions personal "MacTraitor-Pro")
    ++ (hostAssertions work "Seqeratop")
    ++ [
      {
        test = any (
          package: (package.pname or "") == "pi-with-runtime-wrapper"
        ) personal.home-manager.users.${personal.user.name}.home.packages;
        msg = "MacTraitor-Pro must install the wrapped upstream Pi through Home Manager";
      }
      {
        test = personal.modules.agents.pi.roam.enable;
        msg = "MacTraitor-Pro must enable Pi Roam";
      }
      {
        test = any (
          package: (package.pname or "") == "pi-roam"
        ) personal.home-manager.users.${personal.user.name}.home.packages;
        msg = "MacTraitor-Pro must install Pi Roam through Home Manager copyApps";
      }
      {
        test = work.modules.agents.pi.roam.enable;
        msg = "Seqeratop must enable Pi Roam";
      }
      {
        test = personal.modules.desktop.apps.hex.vocabulary ? "Pi Roam";
        msg = "Pi Roam must add its name to Hex vocabulary";
      }
      {
        test = !(hasCask "steipete/tap/codexbar" personal || hasCask "codexbar" personal);
        msg = "MacTraitor-Pro must not reinstall CodexBar alongside Tinybar";
      }
    ];

  failures = filter (assertion: !assertion.test) assertions;
in
pkgs.runCommand "tinybar-darwin-assertions"
  {
    passthru = {
      inherit assertions failures;
    };
  }
  ''
    if [ ${toString (length failures)} -ne 0 ]; then
      echo "${toString (length failures)} Tinybar Darwin assertions failed" >&2
      ${concatMapStrings (failure: ''
        echo ${escapeShellArg failure.msg} >&2
      '') failures}
      exit 1
    fi
    ${spacemanPackage}/bin/spaceman config-check ${../../../../config/spaceman/config.toml}
    mkdir -p "$out"
    echo "All Tinybar Darwin assertions passed." > "$out/result"
  ''
