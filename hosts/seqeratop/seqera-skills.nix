{ config, ... }:
{
  # Seqera's agent-skills repo is private and this one is public, so the skills
  # stay out of the shared catalog and flake.lock. Link them from the local
  # checkout, after the Nix sync that removes everything it does not manage.
  home-manager.users.${config.user.name} =
    { lib, ... }:
    {
      home.activation.seqera-agent-skills = lib.hm.dag.entryAfter [ "dotfiles-agent-skills" ] ''
        for skill in nextflow-bottlenecks; do
          source="$HOME/src/seqera/agent-skills/dist/claude-marketplace/plugins/$skill/skills/$skill"
          target="$HOME/.agents/skills/$skill"
          if [ ! -e "$source/SKILL.md" ]; then
            echo "seqera skill: skipped $skill; not in the ~/src/seqera/agent-skills checkout" >&2
          elif [ -e "$target" ] && [ ! -L "$target" ]; then
            echo "seqera skill: skipped $skill; $target is not a link" >&2
          else
            run ln -sfn "$source" "$target"
          fi
        done
      '';
    };
}
