# Part-time attendance schedule

An opt-in recipe that signs a part-time (兼任) project period in and out on a fixed schedule. It replaces [nycu-parttime-system-tester](https://github.com/zyx1121/nycu-parttime-system-tester).

> [!WARNING]
> Every scheduled run creates a real attendance record. Set it up only for your own job and your own hours.

> [!NOTE]
> The sign-in and sign-out flow is tested up to the confirmation page (`--dry-run`), not with a real submit. Run the dry run below on your first working day and check the record on the part-time system afterwards.

## Schedule

| Time (Asia/Taipei) | Command |
|--------------------|---------|
| 08:00 | `npx -y @zyx1121/nycu parttime sign-in --yes` |
| 12:00 | `npx -y @zyx1121/nycu parttime sign-out --yes` |
| 13:00 | `npx -y @zyx1121/nycu parttime sign-in --yes` |
| 17:00 | `npx -y @zyx1121/nycu parttime sign-out --yes` |

- Each command picks the one row that can be signed now. When no row can, it exits with an error and records nothing, so holidays and days off need no extra rule.
- With more than one project, pass `--row N` from `npx -y @zyx1121/nycu parttime status`.
- The part-time system only answers campus addresses. Run the schedule on a machine on the campus network.

## Before you start

1. Run `npx -y @zyx1121/nycu init` once.
2. Check today's rows: `npx -y @zyx1121/nycu parttime status`.
3. Try a dry run, which stops at the confirmation page: `npx -y @zyx1121/nycu parttime sign-in --dry-run --yes`.

## macOS (launchd)

Save as `~/Library/LaunchAgents/tw.nycu.parttime.plist`, replacing `/opt/homebrew/bin` with the folder that holds `npx` and `uv`:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>tw.nycu.parttime</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/sh</string><string>-c</string>
    <string>case $(TZ=Asia/Taipei date +%H) in 08|13) a=sign-in;; *) a=sign-out;; esac; npx -y @zyx1121/nycu parttime $a --yes</string>
  </array>
  <key>EnvironmentVariables</key>
  <dict><key>PATH</key><string>/opt/homebrew/bin:/usr/bin:/bin</string></dict>
  <key>StartCalendarInterval</key>
  <array>
    <dict><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>12</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>13</integer><key>Minute</key><integer>0</integer></dict>
    <dict><key>Hour</key><integer>17</integer><key>Minute</key><integer>0</integer></dict>
  </array>
  <key>StandardOutPath</key><string>/tmp/nycu-parttime.log</string>
  <key>StandardErrorPath</key><string>/tmp/nycu-parttime.log</string>
</dict>
</plist>
```

The times in `StartCalendarInterval` follow the Mac's time zone, so the Mac must be set to Taipei time. Load it with `launchctl load ~/Library/LaunchAgents/tw.nycu.parttime.plist`, and remove it with `launchctl unload` and deleting the file.

## Linux (cron)

Add with `crontab -e`:

```cron
CRON_TZ=Asia/Taipei
PATH=/usr/local/bin:/usr/bin:/bin
0 8,13 * * 1-5  npx -y @zyx1121/nycu parttime sign-in --yes  >> $HOME/nycu-parttime.log 2>&1
0 12,17 * * 1-5 npx -y @zyx1121/nycu parttime sign-out --yes >> $HOME/nycu-parttime.log 2>&1
```

## Windows (Task Scheduler)

Create 4 daily tasks at 08:00, 12:00, 13:00 and 17:00, with the PC set to Taipei time:

```powershell
foreach ($t in @(@("08:00","sign-in"),@("12:00","sign-out"),@("13:00","sign-in"),@("17:00","sign-out"))) {
  $action = New-ScheduledTaskAction -Execute "npx.cmd" -Argument "-y @zyx1121/nycu parttime $($t[1]) --yes"
  Register-ScheduledTask -TaskName "nycu-parttime-$($t[0].Replace(':',''))" -Action $action -Trigger (New-ScheduledTaskTrigger -Daily -At $t[0])
}
```

Remove them with `Get-ScheduledTask -TaskName "nycu-parttime-*" | Unregister-ScheduledTask -Confirm:$false`.
