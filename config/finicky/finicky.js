// Finicky is the default browser on Seqeratop (hosts/seqeratop/default.nix).
// Meet links open in the Chrome Google Meet app (Work profile); everything else
// opens in Helium. Finicky drops the URL when args are set, so pass it as the
// app launch URL. Opening the app shim with a URL ignores the URL.
const meetAppId = "kjgfgldnnfoeklkmfkjfagphfepbbdan";

export default {
  defaultBrowser: "Helium",
  handlers: [
    {
      match: "meet.google.com/*",
      browser: (url) => ({
        name: "Google Chrome",
        profile: "Work",
        args: [`--app-id=${meetAppId}`, `--app-launch-url-for-shortcuts-menu-item=${url.href}`],
      }),
    },
  ],
};
