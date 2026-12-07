import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
FLAKE = ROOT / "skills" / "flake.nix"


def extract_activation_script() -> str:
    source = FLAKE.read_text()
    match = re.search(
        r'home\.activation\.remove-legacy-claude-skills = .*?\'\'\n(.*?)\n\s*\'\';',
        source,
        re.DOTALL,
    )
    if match is None:
        raise AssertionError("remove-legacy-claude-skills activation script not found")
    lines = match.group(1).splitlines()
    indentation = min(len(line) - len(line.lstrip()) for line in lines if line.strip())
    script = "\n".join(line[indentation:] for line in lines)
    # Nix indented strings escape "${" as "''${".
    return script.replace("''${", "${")


class LegacyClaudeSkillsActivationTest(unittest.TestCase):
    def run_activation(self, home: Path) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["HOME"] = str(home)
        return subprocess.run(
            ["bash", "-eu", "-o", "pipefail", "-c", extract_activation_script()],
            env=env,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_moves_ordinary_skills_to_recoverable_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skill = home / ".claude" / "skills" / "personal" / "SKILL.md"
            skill.parent.mkdir(parents=True)
            skill.write_text("irreplaceable user skill\n")

            result = self.run_activation(home)

            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills" / "skills"
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse((home / ".claude" / "skills").exists())
            self.assertEqual(
                (backup / "personal" / "SKILL.md").read_text(),
                "irreplaceable user skill\n",
            )
            self.assertIn(str(backup), result.stdout)

    def test_moves_ordinary_file_to_recoverable_backup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills = home / ".claude" / "skills"
            skills.parent.mkdir(parents=True)
            skills.write_text("user data\n")

            result = self.run_activation(home)

            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills" / "skills"
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(backup.read_text(), "user data\n")

    def test_removes_only_managed_store_symlink(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills = home / ".claude" / "skills"
            skills.parent.mkdir(parents=True)
            skills.symlink_to(
                "/nix/store/00000000000000000000000000000000-dotfiles-agent-skills-claude"
            )

            result = self.run_activation(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(skills.is_symlink())
            self.assertFalse(
                (home / ".claude" / "skills.pre-dotfiles-agent-skills").exists()
            )

    def test_preserves_unknown_and_dangling_symlinks_in_backup(self) -> None:
        for target in ("../user-skills", "../missing-user-skills"):
            with self.subTest(target=target), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                claude = home / ".claude"
                claude.mkdir()
                if target == "../user-skills":
                    user_skill = home / "user-skills" / "SKILL.md"
                    user_skill.parent.mkdir()
                    user_skill.write_text("user data\n")
                skills = claude / "skills"
                skills.symlink_to(target)

                result = self.run_activation(home)

                backup = claude / "skills.pre-dotfiles-agent-skills" / "skills"
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(backup.is_symlink())
                self.assertEqual(os.readlink(backup), target)
                if target == "../user-skills":
                    self.assertEqual(user_skill.read_text(), "user data\n")

    def test_existing_backup_leaves_both_copies_and_activation_alone(self) -> None:
        """After the one-time migration, any new entry (a stray file, a foreign
        link, .DS_Store) must neither abort activation nor touch either copy.
        Listing each new owner one at a time broke rebuilds three times."""
        for name, make in (
            ("new.txt", lambda p: p.write_text("new\n")),
            (".DS_Store", lambda p: p.write_text("finder\n")),
            ("foreign", lambda p: p.symlink_to("../../elsewhere")),
        ):
            with self.subTest(entry=name), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                skills = home / ".claude" / "skills"
                skills.mkdir(parents=True)
                make(skills / name)
                backup = home / ".claude" / "skills.pre-dotfiles-agent-skills"
                backup.mkdir()
                (backup / "old.txt").write_text("old\n")

                result = self.run_activation(home)

                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue((skills / name).is_symlink() or (skills / name).exists())
                self.assertEqual((backup / "old.txt").read_text(), "old\n")
                self.assertEqual(sorted(p.name for p in backup.iterdir()), ["old.txt"])

    def test_unusual_file_type_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills = home / ".claude" / "skills"
            skills.parent.mkdir(parents=True)
            os.mkfifo(skills)

            result = self.run_activation(home)

            self.assertNotEqual(result.returncode, 0)
            self.assertTrue(skills.exists())
            self.assertFalse(
                (home / ".claude" / "skills.pre-dotfiles-agent-skills").exists()
            )
            self.assertIn("unusual file type", result.stderr)

    def test_module_managed_symlink_dir_survives_an_existing_backup(self) -> None:
        """claude-shared-skill-links recreates ~/.claude/skills as a directory
        of symlinks into ~/.agents/skills. Every activation after the first
        real migration saw that directory, tried to preserve it again, and
        aborted the whole Home Manager run on the existing backup."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            shared = home / ".agents" / "skills" / "lore"
            shared.mkdir(parents=True)
            (shared / "SKILL.md").write_text("shared skill\n")
            skills = home / ".claude" / "skills"
            skills.mkdir(parents=True)
            (skills / "lore").symlink_to(shared)
            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills"
            backup.mkdir()
            (backup / "old.txt").write_text("old\n")

            result = self.run_activation(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((skills / "lore").is_symlink())
            self.assertEqual((backup / "old.txt").read_text(), "old\n")

    def test_rex_stub_skill_dir_survives_an_existing_backup(self) -> None:
        """"rex skill setup" writes a real ~/.claude/skills/rex directory.
        It is Rex's own output, not legacy content to preserve."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            shared = home / ".agents" / "skills" / "lore"
            shared.mkdir(parents=True)
            (shared / "SKILL.md").write_text("shared skill\n")
            skills = home / ".claude" / "skills"
            (skills / "rex").mkdir(parents=True)
            (skills / "rex" / "SKILL.md").write_text("rex stub\n")
            (skills / "lore").symlink_to(shared)
            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills"
            backup.mkdir()
            (backup / "old.txt").write_text("old\n")

            result = self.run_activation(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual((skills / "rex" / "SKILL.md").read_text(), "rex stub\n")
            self.assertEqual((backup / "old.txt").read_text(), "old\n")

    def test_personal_skill_dir_survives_an_existing_backup(self) -> None:
        """A personal skill added to ~/.claude/skills after the migration
        aborted every rebuild on the existing backup."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            shared = home / ".agents" / "skills" / "lore"
            shared.mkdir(parents=True)
            (shared / "SKILL.md").write_text("shared skill\n")
            skills = home / ".claude" / "skills"
            (skills / "slack-todos").mkdir(parents=True)
            (skills / "slack-todos" / "SKILL.md").write_text("personal\n")
            (skills / "lore").symlink_to(shared)
            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills"
            backup.mkdir()
            (backup / "old.txt").write_text("old\n")

            result = self.run_activation(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (skills / "slack-todos" / "SKILL.md").read_text(), "personal\n"
            )
            self.assertTrue((skills / "lore").is_symlink())
            self.assertEqual((backup / "old.txt").read_text(), "old\n")

    def test_claude_code_trash_dir_survives_an_existing_backup(self) -> None:
        """Claude Code moves removed skills into ~/.claude/skills/.trash."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            shared = home / ".agents" / "skills" / "lore"
            shared.mkdir(parents=True)
            (shared / "SKILL.md").write_text("shared skill\n")
            skills = home / ".claude" / "skills"
            (skills / ".trash" / "old-skill").mkdir(parents=True)
            (skills / "lore").symlink_to(shared)
            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills"
            backup.mkdir()

            result = self.run_activation(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((skills / ".trash" / "old-skill").is_dir())

    def test_foreign_symlink_in_skills_dir_still_gets_preserved(self) -> None:
        """Only links into ~/.agents/skills count as module output."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            elsewhere = home / "elsewhere"
            elsewhere.mkdir()
            (elsewhere / "SKILL.md").write_text("user skill\n")
            skills = home / ".claude" / "skills"
            skills.mkdir(parents=True)
            (skills / "mine").symlink_to(elsewhere)

            result = self.run_activation(home)

            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills" / "skills"
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(skills.exists())
            self.assertTrue((backup / "mine").is_symlink())

    def test_repeated_activation_keeps_backup_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            skills = home / ".claude" / "skills"
            skills.mkdir(parents=True)
            (skills / "saved.txt").write_text("saved\n")

            first = self.run_activation(home)
            second = self.run_activation(home)

            backup_file = (
                home
                / ".claude"
                / "skills.pre-dotfiles-agent-skills"
                / "skills"
                / "saved.txt"
            )
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(backup_file.read_text(), "saved\n")

    def test_tool_linked_skill_dir_survives_an_existing_backup(self) -> None:
        """terminal-browser links ~/.claude/skills/terminal-browser into its
        Homebrew Caskroom, which aborted every rebuild on the existing backup."""
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            tool_skill = home / "Caskroom" / "terminal-browser"
            tool_skill.mkdir(parents=True)
            (tool_skill / "SKILL.md").write_text("tool skill\n")
            skills = home / ".claude" / "skills"
            skills.mkdir(parents=True)
            (skills / "terminal-browser").symlink_to(tool_skill)
            backup = home / ".claude" / "skills.pre-dotfiles-agent-skills"
            backup.mkdir()
            (backup / "old.txt").write_text("old\n")

            result = self.run_activation(home)

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue((skills / "terminal-browser").is_symlink())
            self.assertEqual((backup / "old.txt").read_text(), "old\n")


if __name__ == "__main__":
    unittest.main()
