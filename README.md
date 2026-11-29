# maas-cli

Unofficial. Not affiliated with or endorsed by Canonical. MAAS is a trademark of Canonical Ltd.

The MAAS client CLI (`maas`) packaged to run on macOS and Linux without the snap. It's the `maascli` and `apiclient` code from [canonical/maas](https://github.com/canonical/maas) with the server-only commands (`init`, snap setup, regiond commands) taken out. Everything that talks to the MAAS API works the same as the official CLI.

Upstream base: canonical/maas `3.8.0` (445005fe4).

## Install

Homebrew:

```
brew tap jibsonline/tap
brew trust --formula jibsonline/tap/maas-cli
brew install jibsonline/tap/maas-cli
```

pip ([PyPI](https://pypi.org/project/maas-cli/)):

```
pipx install maas-cli      # or: uv tool install maas-cli
```

Use pipx or uv so it gets its own environment. The package ships the upstream `apiclient` module name, which can clash with other packages in a shared environment.

Check it works:

```
maas --help
```

### Versions

Versions follow MAAS releases (`maas-cli 3.8.0` is the client from MAAS 3.8.0). To pin an older series:

```
brew trust --formula jibsonline/tap/maas-cli@3.7
brew install jibsonline/tap/maas-cli@3.7   # keg only
$(brew --prefix maas-cli@3.7)/bin/maas --help
```

The CLI downloads each server's API description at login, so the latest version works fine against older MAAS servers. The older series are there if you want an exact match.

## Updates

A weekly GitHub Action checks canonical/maas for new stable release tags and opens a PR per branch (`main` follows the newest release, `3.6`/`3.7` take patch releases). Squash merging the PR tags the release, updates the tap and publishes to PyPI. To sync by hand:

```
python3 -m pip install pyflakes
scripts/sync.py --tag 3.8.1
```

To upgrade: `brew upgrade maas-cli` or `pipx upgrade maas-cli`.

## Use

```
maas login <profile> http://<maas>:5240/MAAS/ <api-key>
maas <profile> machines read
maas <profile> machine release <system_id> erase=false
```

Profiles are stored in `~/.maascli.db`, same as upstream.

## License

AGPL-3.0, same as MAAS. See LICENSE and NOTICE.
