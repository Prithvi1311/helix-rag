# API Style Guide

## Conventions
All public APIs are REST over HTTPS. JSON field names use snake_case.

## Versioning
The API version is part of the URL path, for example /v1/datasets. Breaking changes require a new major version, and the old version is supported for 12 months after the new one is released.

## Pagination
List endpoints use cursor-based pagination with a default page size of 50 and a maximum of 200.
