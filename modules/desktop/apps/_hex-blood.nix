# Blood Hex's settings rows, rendered at evaluation time. Builtins only, so
# tests can `nix eval --file` it without nixpkgs.
let
  inherit (builtins)
    attrNames
    concatStringsSep
    elem
    filter
    isBool
    length
    listToAttrs
    mapAttrs
    replaceStrings
    ;
  spec = builtins.fromJSON (builtins.readFile ../../../config/hex/dictation-modes.json);
in
rec {
  # Columns of Blood's dictation_modes TSV (src/dictation_modes.blood) with
  # their defaults; null means required.
  modeDefaults = spec.fields;
  inherit (spec) styles;
  # Rows that hold app state or private words, never declared preferences.
  stateKeys = [
    "dictation_modes"
    "replacements"
    "updater_rollout_bucket"
    "vocab_v2_hexwords"
  ];

  value = v: if isBool v then (if v then "1" else "0") else toString v;
  field =
    text:
    if text == "" then
      "\\e"
    else
      replaceStrings [ "\\" "\t" "\n" "\r" "|" ] [ "\\\\" "\\t" "\\n" "\\r" "\\|" ] text;
  row =
    mode:
    let
      m = modeDefaults // mode;
      list = items: concatStringsSep "|" (map field items);
    in
    concatStringsSep "\t" (
      [
        (field m.id)
        (field m.name)
        (value m.global)
        (list m.apps)
        (list m.hosts)
        (field m.style)
        (value m.cjk_spacing)
        (value m.cleanup)
        (value m.auto_submit)
        (field m.model)
        (field m.language)
        (field m.replacements)
      ]
      ++ (if m.transform == "" then [ ] else [ (field m.transform) ])
    );

  # Settings rows exactly as Blood stores them.
  rows =
    { settings, modes }:
    mapAttrs (_: value) settings // { dictation_modes = concatStringsSep "\n" (map row modes); };

  # Profile errors; the module turns each into an assertion.
  errors =
    { settings, modes }:
    let
      ids = map (m: m.id or "") modes;
      unique = length (
        attrNames (
          listToAttrs (
            map (name: {
              inherit name;
              value = null;
            }) ids
          )
        )
      );
      when = condition: message: if condition then [ message ] else [ ];
    in
    when (
      (settings.history_retention or "") == ""
    ) "Hex: declare settings.history_retention; Blood's default keeps history forever"
    ++ map (key: "Hex: settings.${key} is Blood state, not a preference") (
      filter (key: elem key stateKeys) (attrNames settings)
    )
    ++ when (length modes < 1 || length modes > 64) "Hex: Blood takes 1-64 dictation modes"
    ++ when (
      length (filter (m: m.global or false) modes) != 1
    ) "Hex: exactly one dictation mode must be global"
    ++ when (elem "" ids || unique != length ids) "Hex: dictation mode ids must be unique"
    ++ when (builtins.any (
      m: !(elem (m.style or modeDefaults.style) styles)
    ) modes) "Hex: unknown dictation style"
    ++ when (builtins.any (
      m: builtins.any (key: !(builtins.hasAttr key modeDefaults)) (attrNames m)
    ) modes) "Hex: unknown dictation mode field";
}
