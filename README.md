# maas-cli

Unofficial. Not affiliated with or endorsed by Canonical. MAAS is a trademark of Canonical Ltd.

The MAAS client CLI (`maas`) packaged to run on macOS. It's the `maascli` and `apiclient` code from [canonical/maas](https://github.com/canonical/maas) with the server-only commands (`init`, snap setup, regiond commands) taken out. Everything that talks to the MAAS API works the same as the official CLI.

Upstream base: canonical/maas `2050ace06`.

## Install

```
brew tap jibsonline/tap
brew trust --formula jibsonline/tap/maas-cli
brew install jibsonline/tap/maas-cli
```

## Use

```
maas login <profile> http://<maas>:5240/MAAS/ <api-key>
maas <profile> machines read
maas <profile> machine release <system_id> erase=false
```

Profiles are stored in `~/.maascli.db`, same as upstream.

## License

AGPL-3.0, same as MAAS. See LICENSE and NOTICE.
