# Cases for tests/test_hex_words.py: the Nix renderer's output on fixed
# profiles. `nix eval --json --file` this, or read the flake check's copy.
let
  blood = import ../modules/desktop/apps/_hex-blood.nix;
  readJSON = path: builtins.fromJSON (builtins.readFile path);
  # The Macs' shared profile and Meshify's, which Python renders on that host.
  real = {
    mac = readJSON ../config/hex/managed-settings.json;
    meshify = readJSON ../hosts/meshify/omarchy/config/blood-hex/settings.json;
  };
  global = {
    id = "global";
    name = "Global";
    global = true;
  };
  retained = {
    history_retention = "7d";
  };
  declared = [
    global
    {
      id = "notes";
      name = "Notes";
      apps = [
        "Obsidian"
        "a|b"
        ""
      ];
      style = "notes";
    }
    {
      id = "web";
      name = "Tab\tname\\";
      hosts = [ "docs.example" ];
      transform = "x";
    }
  ];
in
{
  roundTrip = rec {
    inherit declared;
    profile = {
      settings = retained // {
        save_audio = true;
      };
      modes = declared;
    };
    rows = blood.rows profile;
  };
  profiles = builtins.mapAttrs (_: profile: {
    inherit profile;
    rows = blood.rows profile;
    errors = blood.errors profile;
  }) real;
  unsafe = map blood.errors [
    {
      settings = { };
      modes = [ global ];
    }
    {
      settings = retained // {
        replacements = "a=>b";
      };
      modes = [ global ];
    }
    {
      settings = retained;
      modes = [ ];
    }
    {
      settings = retained;
      modes = [
        global
        global
      ];
    }
    {
      settings = retained;
      modes = [ (global // { style = "loud"; }) ];
    }
    {
      settings = retained;
      modes = [ (global // { colour = "red"; }) ];
    }
  ];
}
