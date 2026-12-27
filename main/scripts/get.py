#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""Get data from archiver appliance by PV names and time range.

Example:
$ pyarchappl-get --verbose 1 --pv VA:LS1_CA01:BPM_D1129:X_RD --pv VA:LS1_CA01:BPM_D1129:Y_RD \
                 --from-time 2021-04-15T20:10:00.000Z --to-time 2021-04-15T21:25:00.000Z
                 --resample 1min --url http://127.0.0.1:17665
"""
from archappl import set_logging_level
from archappl.client import ArchiverDataClient
from archappl.contrib import get_dataset_with_pvs
from archappl.data import (
    standardize_datetime,
    datetime_with_timezone,
    iso_to_datetime,
    parse_dt
)

import argparse
import logging
import sys
import os
import json

from datetime import datetime

_LOGGER = logging.getLogger(__name__)


class Formatter(argparse.ArgumentDefaultsHelpFormatter, argparse.RawDescriptionHelpFormatter):
    pass


parser = argparse.ArgumentParser(
        description="Retrieve data from Archiver Appliance and export as a file.",
        formatter_class=Formatter)
parser.add_argument('--url', dest='url', default=None,
        help="URL of Archiver Appliance, defaults to the one defined in site configuration file.")
parser.add_argument('--pv', action='append', dest='pv_list',
        help="List of PVs for retrieval, each define with --pv")
parser.add_argument('--pv-file', dest='pv_file', default=None,
        help="A file for PVs, one PV per line (skip line starts with #), append each to pv_list")
parser.add_argument('--from', dest='from_time',
        help="A string of begin time in ISO8601 format, default to '--to' - '--time_span'")
parser.add_argument('--to', dest='to_time',
        help="A string of end time in ISO8601 format, defaults to now.")
parser.add_argument('--time-span', dest='time_span', type=str, default="6 hours",
        help='''The relative time shift w.r.t. 'to_time' set with '--to',

Relative time difference defined in valid units:
*years*, *months*, *weeks*, *days*, *hours*, *minutes*, *seconds*,
*microseconds*, and some unit alias: *year*, *month*, *week*, *day*,
*hour*, *minute*, *second*, *microsecond*, *mins*, *secs*, *msecs*,
*min*, *sec*, *msec*, could be linked by string 'and' or ',',
ends with 'before' or 'ago' (optional), e.g. '5 mins before',
'1 hour and 30 mins before', '15 seconds ago', etc.
''')
parser.add_argument('--use-json', action='store_true',
        help="Fetch data in the form of JSON")
parser.add_argument('--resample', dest='resample', default=None,
        help="The offset string/object representing target conversion, e.g. '1S' for resample with 1 second")
parser.add_argument('--verbose', '-v', action='count', default=0,
        help="Show progress with -v, add descriptions with -vv, "
             "and also show full requested URLs with -vvv.")
parser.add_argument('--log-level', type=str.upper,
        choices=('DEBUG', 'INFO', 'WARNING', 'ERROR', 'CRITICAL'),
        help="Set the logging level for this command, overriding PYARCHAPPL_LOG_LEVEL "
             "after argument parsing. Independent of -v.")
parser.add_argument('--version', action='store_true',
        help="Print out version info")
parser.add_argument('-o', '--output', dest='output', default=None,
        help="File path for output data, print to stdout if not defined")
parser.add_argument('-f', '--output-format', dest='fmt', default='csv',
        help="File format for output data, supported: csv, hdf, excel, html, ...")
parser.add_argument('--format-args', dest='fmt_args', type=json.loads, default='{}',
        help="Additional arguments passed to data export function in the form of dict, "
             '''e.g. '{"key":"data"}' (for hdf format)''')
parser.add_argument('--log-file', dest='logfile', default=None,
        help="File path for log messages, print to stdout if not defined.")
parser.add_argument('--last-n', '-n', dest='last_n', type=int, default=0,
        help="Limit the maximum number of most recent samples to retrieve for each PV; "
             "for multiple PVs, limit the PV with fewest samples to the defined value.")
parser.add_argument('--show-config', action='store_true',
        help="Print the site configuration with essential dependencies and their versions.")
parser.add_argument('--fillna-method', dest='fillna_method', default='ffill',
        help="The method defines how the invalid data (NaN) should be filled, "
             "defaults to 'ffill', the last valid one is used, other options: "
             "'linear', 'nearest', 'bfill', or 'none' keep as-is.")

parser.epilog = \
"""
Examples:
# Retrieve raw PV data in the defined time frame
$ {n} -o data.csv -v \\
  --pv VA:LS1_CA01:BPM_D1129:XPOS_RD --pv VA:LS1_CA01:BPM_D1129:YPOS_RD  \\
  --from 2021-04-15T20:10:00.000Z --to 2021-04-15T21:25:00.000Z \\

# Align the timestamps, resample at 1 second
$ {n} -o data.csv -v \\
  --pv VA:LS1_CA01:BPM_D1129:XPOS_RD --pv VA:LS1_CA01:BPM_D1129:YPOS_RD  \\
  --from 2021-04-15T20:10:00.000Z --to 2021-04-15T21:25:00.000Z \\
  --resample 1S

# Load PV names from a file
$ {n} --output data.csv -vv \\
  --pv-file pvlist.txt \\
  --from 2021-04-15T20:10:00.000Z --to 2021-04-15T21:25:00.000Z \\

# Bypass log messages to a file
$ {n} -vv --pv-file pvlist.txt \\
  --from 2021-04-15T20:10:00.000Z --to 2021-04-15T21:25:00.000Z \\
  --url http://127.0.0.1:17665 \\
  --output data.csv \\
  --log-level info --log-file fetch.log

# Time format:
  The following time strings with different timezones define the same time:
  2021-04-15T21:25:00.000Z (GMT)
  2021-04-15T17:25:00.00-04:00 (America/New_York)
""".format(n=os.path.basename(sys.argv[0]))


def main():
    args = parser.parse_args(sys.argv[1:])
    if args.log_level is not None:
        set_logging_level(args.log_level)
    _LOGGER.debug(f"Executing {os.path.basename(sys.argv[0])} {sys.argv[1:]} ...")

    if args.version:
        from archappl import __version__
        from .utils import print_deps
        print(f"PyArchAppl: {__version__}")
        print_deps()
        sys.exit(0)

    if args.show_config:
        from .utils import print_site_config
        print_site_config()
        sys.exit(0)

    # log file
    if args.logfile is not None:
        _handler = logging.FileHandler(args.logfile)
        _fmt = logging.Formatter(
                fmt="[%(asctime)s.%(msecs)03d] "
                    "%(levelname)s: %(name)s: %(message)s",
                datefmt="%Y%m%dT%H:%M:%S")
        _handler.setFormatter(_fmt)
        _LOGGER.parent.addHandler(_handler)
        #
        _LOGGER.info(f"Write log messages to {args.logfile}")

    # time range
    t_now_o, t_now = standardize_datetime(datetime_with_timezone(datetime.now()))

    #
    time_span = f"{args.time_span} before"
    if args.to_time is None:
        # use now as to_time
        t2_o, t2 = t_now_o, t_now
        _LOGGER.warning(f"  --to is not defined, defaults to '{t_now}'.")
    else:
        try:
            t2_o, t2 = iso_to_datetime(args.to_time)
        except ValueError:
            _LOGGER.error(f"Invalid ISO time format via '--to', see -h.")
            sys.exit(1)

    if args.from_time is None:
        # compute based on t2 and time-span
        t1_o = parse_dt(time_span, t2_o)
        _, t1 = standardize_datetime(t1_o, "UTC")
        _LOGGER.warning(f"--from is not defined, defaults to '{t1}'.")
    else:
        try:
            _, t1 = iso_to_datetime(args.from_time)
        except ValueError:
            _LOGGER.error(f"Invalid ISO time format via '--from', see -h.")
            sys.exit(1)

    _LOGGER.info(f"Time range: '{t1}' - '{t2}'")

    # pv list
    if args.pv_list is None:
        pv_list = []
    else:
        pv_list = args.pv_list
        _LOGGER.info(f"Defined {len(pv_list)} PVs via '--pv'")
    try:
        with open(args.pv_file, "r") as fp:
            i = 0
            for line in fp:
                if line.startswith("#"):
                    continue
                if line.strip() not in pv_list:
                    pv_list.append(line.strip())
                    i += 1
    except:
        pass
    else:
        _LOGGER.info(f"Read {i} PVs from '{args.pv_file}'")
    if not pv_list:
        parser.print_help()
        sys.exit(1)

    # client
    if args.url is None:
        client = ArchiverDataClient()
    else:
        client = ArchiverDataClient(url=args.url)
    if args.use_json:
        client.format = "json"
    _LOGGER.debug(f"{client}")

    dset = get_dataset_with_pvs(pv_list, t1, t2, client=client,
                                resample=args.resample, verbose=args.verbose,
                                last_n=args.last_n, fillna_method=args.fillna_method)
    if dset is None:
        _LOGGER.warning("No data to output.")
        sys.exit(1)
    output = args.output
    if output is None:
        try:
            print(dset.to_string())
            sys.stdout.flush()
        except BrokenPipeError:
            devnull = os.open(os.devnull, os.O_WRONLY)
            os.dup2(devnull, sys.stdout.fileno())
            sys.exit(1)
    else:
        attr_fmt = f"to_{args.fmt}"
        if hasattr(dset, attr_fmt):
            if args.fmt == 'hdf':
                if 'key' not in args.fmt_args:
                    args.fmt_args['key'] = 'data'
                    _LOGGER.info("Set 'key' to 'data' by default for HDF format, see '--format-args'")
            getattr(dset, attr_fmt)(output, **args.fmt_args)
        else:
            _LOGGER.info(f"{args.fmt}: not supported export function.")
            sys.exit(1)
