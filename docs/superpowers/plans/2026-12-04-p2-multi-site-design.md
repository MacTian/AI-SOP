# P2-3 Multi-Site Management — Design Outline

> Status: **deferred**. Multi-site is a product/architecture decision that
> needs pilot feedback on tenancy, deployment, and data ownership. It is not
> implemented in this pass.

## Goal

Manage several plants/sites from one control plane: sites, cameras, SOP
versions, and deployments, with per-site access control and roll-up health.

## Proposed entities

| Entity | Key fields |
|--------|------------|
| `sites` | id, name, timezone, contact, status |
| `site_cameras` | id, site_id, label, source_uri, runtime_status |
| `sop_versions` | id, sop_id, version, yaml_hash, published_at |
| `deployments` | id, site_id, camera_id, sop_version_id, status |
| `site_users` | user_id, site_id, role |

## API sketch

```
GET  /api/sites
POST /api/sites
GET  /api/sites/{id}/cameras
POST /api/sites/{id}/deployments
GET  /api/sites/{id}/health
```

## Key decisions before implementation

1. **Tenancy model**: shared database with `site_id` scoping vs database per
   site. Affects RBAC, backups, and upgrades.
2. **Edge topology**: bridge/edge agent per site (recommended) vs central
   inference. Determines offline behavior and bandwidth.
3. **SOP version lifecycle**: draft → published → deployed, with rollback.
4. **Access model**: per-site roles vs global roles with site grants.
5. **Data retention**: records/screenshots per site, export/delete policy.

## Recommended next step

Run one pilot with a single site, capture the deployment/versioning workflow,
then implement sites + deployments before multi-tenant RBAC.
