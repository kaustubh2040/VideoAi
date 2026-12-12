# Creates a Windows scheduled task that runs run_daily.bat every day.
# Usage (PowerShell): .\install_schedule.ps1 -Time "05:30"
param([string]$Time = "05:30")
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$action = New-ScheduledTaskAction -Execute "$here\run_daily.bat" -WorkingDirectory $here
$trigger = New-ScheduledTaskTrigger -Daily -At $Time
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -ExecutionTimeLimit (New-TimeSpan -Hours 3)
Register-ScheduledTask -TaskName "LocalShortsStudio Daily" -Action $action -Trigger $trigger -Settings $settings -Force
Write-Host "Scheduled: LocalShortsStudio Daily at $Time. Remove with: Unregister-ScheduledTask -TaskName 'LocalShortsStudio Daily'"
