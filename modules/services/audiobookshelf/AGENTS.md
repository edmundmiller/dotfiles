# Audiobookshelf

Library directories come from `libraryDirs`; their setgid mode and ownership are
set by the tmpfiles rule in `default.nix`, so SSH uploads inherit the service
group. Book files use group `audiobookshelf` and mode 660; organize by
author/book directory.

After an authorized upload, `stat` and
`sudo -u audiobookshelf test -r <book>` confirm that the service can read it.
If scheduled discovery isn't enough, rescan through the UI or API. Never write
to the SQLite database under `/var/lib/audiobookshelf` directly.

Run `hey check modules/services/audiobookshelf` before an authorized NUC build.
A healthy unit and HTTP 200 only show the service is up. Uploads also need
the ownership and readability checks above.
