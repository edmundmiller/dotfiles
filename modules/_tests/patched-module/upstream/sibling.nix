{ lib, ... }:
{
  options.demo.sibling = lib.mkOption {
    type = lib.types.bool;
    default = true;
  };
}
