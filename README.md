# maas-cli

The MAAS client CLI (`maas`) packaged to run on macOS. It's the `maascli` and `apiclient` code from [canonical/maas](https://github.com/canonical/maas) with the server-only commands (`init`, snap setup, regiond commands) taken out. Everything that talks to the MAAS API works the same as the official CLI.

Upstream base: canonical/maas `6a1c6a31d`.

## Install

```
brew install jchacko-sre/tap/maas-cli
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
