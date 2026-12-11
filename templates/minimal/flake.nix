{
  description = "A grossly incandescent nixos config.";

  inputs = {
    dotfiles.url = "github:edmundmiller/dotfiles";
  };

  outputs =
    { dotfiles, ... }:
    {
      nixosConfigurations = dotfiles.lib.mapHosts ./hosts {
        imports = [ ];
      };
    };
}
