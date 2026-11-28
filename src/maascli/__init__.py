# Copyright 2012-2016 Canonical Ltd.  This software is licensed under the
# GNU Affero General Public License version 3 (see the file LICENSE).

"""The MAAS command-line interface."""

import os
import sys

from maascli.parser import get_deepest_subparser, prepare_parser


def main(argv=sys.argv):
    # If no arguments have been passed be helpful and point out --help.
    verbose_errors = "MAAS_CLI_VERBOSE_ERRORS" in os.environ

    parser = prepare_parser(argv)

    try:
        options = parser.parse_args(argv[1:])
        if hasattr(options, "execute"):
            options.execute(options)
        else:
            sub_parser = get_deepest_subparser(parser, argv[1:])
            # This mimics the error behaviour provided by argparse 1.1 from
            # PyPI (which differs from argparse 1.1 in the standard library).
            sub_parser.error("too few arguments")
    except KeyboardInterrupt:
        raise SystemExit(1)  # noqa: B904
    except Exception as error:
        show = getattr(error, "always_show", False)
        if options.debug or show or verbose_errors:
            raise
        else:
            # Note: this will call sys.exit() when finished.
            parser.error("%s" % error)
