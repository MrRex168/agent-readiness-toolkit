# Release checklist

For the published v0.2.0 release, see the [release notes and validation record](release-notes-v0.2.0.md#release-validation).

## Automated checks

- Run the full supported Python matrix and package smoke job.
- Build and install the wheel and source distribution in fresh environments.
- Verify the CLI entry point, offline snapshot, comparison, and benchmark workflows.

## Evidence and documentation

- Use the [validation protocol](real-world-validation.md) to collect or replay appropriate evidence. Verify the saved fingerprints and record disagreements and how they were resolved.
- Check the README commands against the release tag and the built package.
- Check supported Python versions, output formats, and exit codes. Update the changelog, release notes, and links.
- Describe the sampled scope, static findings, and any incomplete evidence. Publish scoring and transport limits alongside the examples.

## Publication

- Confirm the GitHub release points to the verified tag.
- Verify a clean install from the published tag and replay its bundled example.
