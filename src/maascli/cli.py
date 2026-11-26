# Copyright 2012-2025 Canonical Ltd.  This software is licensed under the
# GNU Affero General Public License version 3 (see the file LICENSE).

"""CLI management commands."""

import argparse
from pathlib import Path
from textwrap import fill

from OpenSSL import crypto

from apiclient.creds import convert_tuple_to_string
from maascli.api import fetch_api_description
from maascli.auth import (
    check_valid_apikey,
    obtain_credentials,
    UnexpectedResponse,
)
from maascli.command import Command, CommandError
from maascli.config import ProfileConfig
from maascli.utils import api_url, parse_docstring, safe_name

CERTS_DIR = Path("~/.maascli.certs").expanduser()


class cmd_login(Command):
    """Log in to a remote API, and remember its description and credentials.

    If credentials are not provided on the command-line, they will be prompted
    for interactively.
    """

    def __init__(self, parser):
        super().__init__(parser)
        parser.add_argument(
            "profile_name",
            metavar="profile-name",
            help=(
                "The name with which you will later refer to this remote "
                "server and credentials within this tool."
            ),
        )
        parser.add_argument(
            "url",
            type=api_url,
            help=(
                "The URL of the remote API, e.g. http://example.com/MAAS/ "
                "or http://example.com/MAAS/api/2.0/ if you wish to specify "
                "the API version."
            ),
        )
        parser.add_argument(
            "credentials",
            nargs="?",
            default=None,
            help=(
                "The credentials, also known as the API key, for the "
                "remote MAAS server. These can be found in the user "
                "preferences page in the web UI; they take the form of "
                "a long random-looking string composed of three parts, "
                "separated by colons."
            ),
        )
        parser.add_argument(
            "--cacerts",
            help="Certificate CA file in PEM format",
            type=argparse.FileType(),
        )
        parser.add_argument(
            "-k",
            "--insecure",
            action="store_true",
            help="Disable SSL certificate check",
            default=False,
        )
        parser.set_defaults(credentials=None)

    def __call__(self, options):
        if options.insecure and options.cacerts:
            raise SystemExit(
                "You cannot use both cacerts and insecure arguments."
            )

        cacerts = None
        # temporary cacerts file, used to check for bogus credentials
        # if credentials are correct, cacerts content is stored in profile
        cacerts_path = None
        if options.cacerts is not None:
            cacerts = options.cacerts.read()
            try:
                crypto.load_certificate(
                    crypto.FILETYPE_PEM, cacerts.encode("utf-8")
                )
            except crypto.Error:
                raise CommandError("Invalid PEM material")  # noqa: B904

            if not CERTS_DIR.exists():
                CERTS_DIR.mkdir()
            profile_name = options.profile_name
            cacerts_path = CERTS_DIR / (profile_name + ".pem")
            cacerts_path = Path(cacerts_path)
            cacerts_path.write_text(cacerts)

        # Try and obtain credentials interactively if they're not given, or
        # read them from stdin if they're specified as "-".
        credentials = obtain_credentials(
            options.url, options.credentials, cacerts_path, options.insecure
        )

        # Check for bogus credentials. Do this early so that the user is not
        # surprised when next invoking the MAAS CLI.
        if credentials is not None:
            try:
                valid_apikey = check_valid_apikey(
                    options.url,
                    credentials,
                    cacerts_path,
                    options.insecure,
                )
            except UnexpectedResponse as e:
                raise SystemExit("%s" % e)  # noqa: B904
            else:
                if not valid_apikey:
                    raise SystemExit("The MAAS server rejected your API key.")
        # Get description of remote API.
        description = fetch_api_description(
            options.url, cacerts_path, options.insecure
        )
        # Save the config.
        profile_name = options.profile_name
        with ProfileConfig.open(create=True) as config:
            config[profile_name] = {
                "credentials": credentials,
                "description": description,
                "name": profile_name,
                "url": options.url,
                "cacerts": cacerts,
            }
            profile = config[profile_name]
        self.print_whats_next(profile)

    @staticmethod
    def print_whats_next(profile):
        """Explain what to do next."""
        what_next = [
            "You are now logged in to the MAAS server at {url} "
            "with the profile name '{name}'.",
            "For help with the available commands, try:",
            "  maas {name} --help",
        ]
        print()
        for message in what_next:
            message = message.format(**profile)
            print(fill(message))
            print()


class cmd_refresh(Command):
    """Refresh the API descriptions of all profiles.

    This retrieves the latest version of the help information for each
    profile.  Use it to update your command-line client's information after
    an upgrade to the MAAS server.
    """

    def __call__(self, options):
        try:
            with ProfileConfig.open() as config:
                for profile_name in config:
                    profile = config[profile_name]
                    url = profile["url"]
                    profile["description"] = fetch_api_description(url)
                    config[profile_name] = profile
        except FileNotFoundError:
            return


class cmd_logout(Command):
    """Log out of a remote API, purging any stored credentials.

    This will remove the given profile from your command-line  client.  You
    can re-create it by logging in again later.
    """

    def __init__(self, parser):
        super().__init__(parser)
        parser.add_argument(
            "profile_name",
            metavar="profile-name",
            help=(
                "The name with which a remote server and its credentials "
                "are referred to within this tool."
            ),
        )

    def __call__(self, options):
        with ProfileConfig.open() as config:
            del config[options.profile_name]
        profile_name = options.profile_name
        cacerts_path = CERTS_DIR / (profile_name + ".pem")
        cacerts_path.unlink(missing_ok=True)


class cmd_list(Command):
    """List remote APIs that have been logged-in to."""

    def __call__(self, options):
        try:
            with ProfileConfig.open() as config:
                for profile_name in config:
                    profile = config[profile_name]
                    url = profile["url"]
                    creds = profile["credentials"]
                    if creds is None:
                        print(profile_name, url)
                    else:
                        creds = convert_tuple_to_string(creds)
                        print(profile_name, url, creds)
        except FileNotFoundError:
            return


# Built-in commands to the maascli.
COMMANDS = {
    "login": cmd_login,
    "logout": cmd_logout,
    "list": cmd_list,
    "refresh": cmd_refresh,
}


def register_cli_commands(parser):
    """Register the CLI's meta-subcommands on `parser`."""

    def add_command(name, command):
        help_title, help_body = parse_docstring(command)
        arg_name = safe_name(name)
        if command.hidden:
            command_parser = parser.subparsers.add_parser(arg_name)
        else:
            command_parser = parser.subparsers.add_parser(
                arg_name,
                help=help_title,
                description=help_title,
                epilog=help_body,
            )
        command_parser.set_defaults(execute=command(command_parser))

    for name, command in COMMANDS.items():
        add_command(name, command)
