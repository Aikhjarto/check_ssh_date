# check_ssh_date

A Nagios/Icinga plugin that checks the clock offset of a remote host. It runs
`date` on the remote host via ssh and compares it to the local clock, for
hosts that have no NTP service to query.

```sh
check_ssh_date.py -H host.example.org -u monitoring -w 1 -c 5
```

```
SSH DATE OK - the remote time is off by 0.012 seconds|'offset'=0.012s;-1:1;-5:5;; 'ssh_time'=0.153s;;;0;
```

| Option | Meaning |
|---|---|
| `-H` | The remote host |
| `-u`, `-p`, `-i` | The remote user, the ssh port and the private key file; by default the ones from the ssh configuration |
| `-w`, `-c` | WARNING or CRITICAL when the offset is more than this many seconds, in either direction |
| `-t` | Give up after this many seconds (default: 10) |
| `-V` | Show the version |
| `-h` | Show the help |

A positive offset means the remote clock is behind the local one. The remote
time is compared to the local time in the middle of the ssh call, so the time
to connect does not count as offset. The perfdata also has the duration of the
ssh call, which is about the uncertainty of the offset.

The remote command is `date +%s.%N`. A `date` without `%N` (busybox, BSD) only
gives whole seconds; the check then assumes the middle of that second.

## ssh

ssh runs with `BatchMode=yes`, so it never asks for a password: the monitoring
user needs a key that the remote host accepts, and the host key of the remote
host must be known. Connect once by hand as the monitoring user to accept it.

The key can be restricted to the one command in `authorized_keys` on the
remote host:

```
command="LC_ALL=C date +%s.%N",no-port-forwarding,no-X11-forwarding,no-agent-forwarding,no-pty ssh-ed25519 AAAA... monitoring
```

If ssh fails, the check is UNKNOWN with the error message of ssh.

## Tests

```sh
python3 -m unittest discover -s tests -v
```

The tests use a fake ssh and need no remote host.

## License

GPL-2.0-or-later, see [LICENSE](LICENSE).
