# Splunk Integration Notes

## On-Prem Pattern

Use a Splunk Universal Forwarder on each Pega application node and monitor the directory where `prlogging` writes application and service logs.

Starter assets in this folder:

- [`inputs.conf`](/Users/aniruddha/Documents/New%20project/splunk/inputs.conf)
- [`props.conf`](/Users/aniruddha/Documents/New%20project/splunk/props.conf)

Recommended flow:

1. Install the forwarder on each Pega node.
2. Point the monitor stanza at the real Pega log directory for that environment.
3. Confirm sourcetypes and timestamps with a test index before promoting to production.
4. Build saved searches for scheduler failures, connector exceptions, and SLA-related warnings.

## Pega Cloud Note

The source document called out that managed Pega Cloud deployments may restrict custom forwarders or agents. In that case, keep the sourcetype conventions from this folder, but implement them through the managed log streaming path your Pega Cloud tenant supports rather than assuming direct file access.
