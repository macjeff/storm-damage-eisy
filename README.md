# Storm Damage for eisy

NEW in 1.1: Now supports UD Mobile and Alexa direct alerts (requires the [Alexa Devices plugin](https://github.com/macjeff/alexa-devices-eisy)).

![Storm Damage nodes on the eisy](storm-damage.png)

Get warned before a storm, and know when to check your house after one: severe storm outlooks and reports of tornadoes, wind damage and large hail measured from your actual street address, ready for your programs. No account and no key.

- Enter your actual street address, not just a ZIP code, so distances are from your house (a ZIP code works too)
- Storm Outlook for today, tomorrow and day 3: from No Storms up to High Risk, with tornado, damaging wind and large hail chances
- Check Your Property: turns on when a tornado, wind damage or large hail is reported close to home, and stays on until you clear it. You set the distance and hail size
- Storm History: hail, wind damage and tornado reports near you for the past year, with the six latest dates, handy when you talk to a roofer or insurer
- Up to four extra ZIP codes, such as a cabin, an office or family, each with its damage reports and storm risk
- New, Latest and Closest Damage show the type, distance, direction, time, place, details, hail size and wind speed
- Damage Summary counts wind damage (trees and power lines), hail, lightning, flooding, tornado and snow or ice reports
- A Test Report button lets you try your programs on a calm day

Program ideas: get a message when today's risk reaches Enhanced, or when Check Your Property turns on.

Good to know: United States only; storm outlooks cover the lower 48. Reports come from spotters and emergency crews and can arrive hours later, so this is not a safety warning system, and a history of reports is not proof of damage to your home. There is no county setting; you choose the radius. A street address is looked up with the free US Census Bureau service, and ZIP codes with the free zippopotam.us service, to find their map position. Data: NOAA Storm Prediction Center outlooks, and National Weather Service Local Storm Reports through the Iowa Environmental Mesonet. Not affiliated with NOAA or Iowa State University.

7-day free trial.

FULLY COMPATIBLE WITH NEW EISY PLUGINS.

## Setup and settings

Warns you before a storm, shows the damage reported near you, and tells you when to check your own property.

**Area covered:** Reports within **radius_miles** of your address or ZIP code (25 unless you change it). There is no county setting; raise the number to cover a wider area.

### Set it up
1. Type your street address in **address** (for example 100 Main St, Springfield, IL), or just your 5 digit ZIP code in **zip_code**.
2. Change **radius_miles** if you want to look closer or farther than 25 miles.
3. Press **Save Changes**, then wait a minute.

No account or key is needed. Storm report places are often the nearest town, so distances are approximate.

### What you will see
- **Storm Outlook Today, Tomorrow and Day 3**: the severe storm risk at your home, from No Storms up to High Risk, with tornado, wind and hail chances. Lower 48 states only.
- **Property Check**: changes to **Check Your Property** when a tornado, wind damage or large hail is reported close to you. It stays that way until you press **Clear Alert** on that node.
- **Storm History**: hail, wind damage and tornado reports near you over the past year, with the six latest dates. The first load can take a few minutes.
- **Place 2 to Place 5**: one node for each extra ZIP code you enter, with its damage reports and storm risk.
- **New Damage**: a report first seen in the last 30 minutes. Use this one in programs.
- **Latest Damage**: the most recent report.
- **Closest Damage**: the nearest report.
- **Damage Summary**: how many reports of each kind (wind damage to trees and power lines, hail, lightning, flooding, tornado, snow or ice).

Each report shows the type, distance, direction, how long ago, place and the report text in Details 1 to 4. **No Damage** with distance 999 means there is nothing to report.

### Buttons on the controller
- **Update Now**: check again right away. It checks by itself every 10 minutes.
- **Test Report (5 minutes)**: shows a fake report so you can try your programs.
- **Restart Plugin**: restarts the plugin if it stops updating.

### Make an alert program
- **Damage nearby:** If New Damage Report is not No Damage, send your notification.
- **Check the house:** If Property Check Property is Check Your Property, send your notification.
- **Before the storm:** If Storm Outlook Today Risk is Enhanced Risk (add Moderate and High with Or), send your notification.

Press **Test Report** to try the first two.

### Settings
- **address**: your U.S. street address with town and state. Distances are then measured from your house. It is sent to the free US Census Bureau lookup to find the map position, and stays in your plugin settings. If it is not found, the ZIP code is used. Fill in both address and zip_code: the address is used, and the ZIP code is the backup.
- **zip_code**: your U.S. ZIP code, used when address is blank. It is sent once to the free zippopotam.us service to find your map position.
- **radius_miles**: how far to look. Default 25.
- **hours**: how long a report stays listed. Default 24, up to 72.
- **rain_snow_totals**: true also lists snow amount reports. Default false.
- **latitude**, **longitude**: optional. Fill both to use an exact spot. West longitude is negative.
- **zip_code_2** to **zip_code_5**: optional extra places, such as a cabin, an office or family.
- **property_miles**: how close a report must be for Property Check. Default 5.
- **property_hail_inches**: smallest hail that counts. Default 1.
- **property_wind_mph**: wind speed that counts when no damage is mentioned. Default 58.
- **history_miles**: how far Storm History looks. Default 10. 9999 days means nothing on file.
- **states**: optional, such as VA,MD,DC. Blank uses your state and the ones next to it.

**Reports come from spotters and emergency crews, often hours after the damage. This is not a safety warning system.** United States only.

Storm history is a list of reports, not proof of damage to your home. Outlooks: NOAA Storm Prediction Center. Data: National Weather Service Local Storm Reports, read through the Iowa Environmental Mesonet at Iowa State University. Reports come from spotters and emergency crews and can arrive hours after the event. Coverage is the United States. Not a safety warning system; no affiliation with the National Weather Service or Iowa State University.

## Phone alerts (UD Mobile)

Supports direct UD Mobile alerts, with no program to write: damaging weather reported close to your property, a severe storm risk today or tomorrow, and damage reported in your area or at your other ZIP codes. Off until you turn them on.

1. On your phone, install the UD Mobile app, sign in to this eisy and allow notifications.
2. In this plugin's Configuration, add a custom parameter named `phone_alerts` with the value `yes`, and Save.
3. Optional: to alert one UD Mobile group only, add `alert_group` with the group's name exactly as UD Mobile shows it.
4. Optional: add `alert_skip` with the alerts you do not want, separated by commas: property, risk, damage, places.
5. Reload the eisy page, open the Storm Damage Controller node and press **Send Test Alert**.

## Alexa alerts

Supports Alexa alerts (requires the Alexa Devices plugin): your Echo or speaker group says the same alerts. Off until you turn them on.

1. Install **Alexa Devices**, version 2.1 or newer, from the eisy plugin store, and sign it in to Amazon. Page: https://github.com/macjeff/alexa-devices-eisy Forum: https://forum.universal-devices.com/topic/47873-alexa-devices-21-speaks-for-other-plugins/
2. In this plugin's Configuration, add `alexa_alerts` with the value `yes`, and Save.
3. Choose the Echo or speaker group: `alexa_device` is its number; leave it empty or 0 for All Devices. To find the number of another one: on the Alexa Devices Announcements node use Set Target to pick it, then open http://YOUR-EISY-ADDRESS/rest/nodes/NODE-ADDRESS in a web browser (NODE-ADDRESS is the address shown for that node in the Nodes list, such as n057_say) and sign in with your eisy login. On the line that names your Echo or group, the number after value= is what to type. Do not count places in the list, because numbers can be skipped. Speaker groups work too, so one group can reach many Echos.
4. Optional: `alexa_message` for your own wording, with {what} where the alert goes. Start it with `[announce]` for a chime.
5. Press **Send Test Alert**. The Echo says it within a few seconds.

`alert_skip` applies to both. Alerts are checked once a minute, starting a few minutes after the plugin starts. They are extra notice only.

## Plugin notices

The messages this plugin shows on its own page about a problem (a failed sign-in, a lost connection and the like) can also alert you. Each is a separate setting, off until you add it: add a custom parameter named `Alert on plugin problem to UD Mobile` with the value `yes`, and/or one named `Alert on plugin problem to Alexa` with the value `yes`, then Save. Optional: `notice_group` sends the UD Mobile ones to another group than `alert_group`. Each problem is sent once, when it first appears. Alexa speaks on the Echo or speaker group set in `alexa_device` (empty or 0 is All Devices) and needs the Alexa Devices plugin.

## Changelog

### 1.1.0 - December 27, 2026

- New: direct UD Mobile alerts and Alexa alerts, off until you turn them on
- New: Send Test Alert command on the controller node

1.0.0 - December 27, 2026
- First store release.
