{ lib, ... }:
{
  imports = [ ./sibling.nix ];

  options.demo.greeting = lib.mkOption {
    type = lib.types.str;
    default = "hello";
  };
}
