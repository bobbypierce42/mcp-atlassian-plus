"""Jira Cloud status inventory and usage-mapping operations."""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import parse_qs, urlparse

from mcp_atlassian.models.jira import JiraStatusDefinition, JiraStatusSearchPage
from mcp_atlassian.utils.urls import path_segment

from .client import JiraClient


class StatusAdministrationMixin(JiraClient):
    """Mixin for official Jira Cloud status inventory and usage endpoints."""

    def list_statuses(
        self,
        *,
        project_id: str | None = None,
        include_global_statuses: bool = True,
        search_string: str | None = None,
        status_category: str | None = None,
        start_at: int = 0,
        max_results: int = 50,
    ) -> dict[str, Any]:
        """Collect the complete paginated Jira status inventory."""
        self._require_status_cloud()
        if start_at < 0 or max_results < 1:
            raise ValueError(
                "start_at must be non-negative and max_results must be positive"
            )

        params: dict[str, Any] = {
            "startAt": start_at,
            "maxResults": max_results,
            "includeGlobalStatuses": include_global_statuses,
        }
        if project_id:
            params["projectId"] = project_id
        if search_string:
            params["searchString"] = search_string
        if status_category:
            params["statusCategory"] = status_category

        aggregate: dict[str, Any] | None = None
        values: list[dict[str, Any]] = []
        seen_pages: set[str] = set()

        while True:
            page = self._get_api3("statuses/search", params)
            if not isinstance(page, dict):
                raise ValueError("Jira status search response must be an object")
            status_page = JiraStatusSearchPage.from_api_response(page)
            if aggregate is None:
                aggregate = status_page.to_simplified_dict()
                aggregate["values"] = []
            values.extend(status.to_simplified_dict() for status in status_page.values)

            next_page = status_page.next_page
            if status_page.is_last is True or not next_page:
                break
            page_key = json.dumps(params, sort_keys=True, default=str)
            if page_key in seen_pages:
                raise ValueError("Jira status search returned a repeated page")
            seen_pages.add(page_key)
            params = self._query_params_from_next_page(next_page)

        if aggregate is None:
            raise ValueError("Jira status search returned no pages")
        aggregate["values"] = values
        aggregate["isLast"] = True
        aggregate.pop("nextPage", None)
        return aggregate

    def get_status(self, status_id_or_name: str) -> dict[str, Any]:
        """Retrieve one status by ID or name."""
        self._require_status_cloud()
        if not status_id_or_name.strip():
            raise ValueError("status_id_or_name is required")
        response = self._get_api3(f"status/{path_segment(status_id_or_name)}")
        if not isinstance(response, dict):
            raise ValueError("Jira status response must be an object")
        return JiraStatusDefinition.from_api_response(response).to_simplified_dict()

    def get_statuses_by_ids(self, status_ids: list[str]) -> list[dict[str, Any]]:
        """Retrieve multiple statuses by their exact Jira IDs."""
        self._require_status_cloud()
        normalized_ids = self._normalize_status_ids(status_ids)
        response = self._get_api3("statuses", {"id": normalized_ids})
        if not isinstance(response, list) or any(
            not isinstance(status, dict) for status in response
        ):
            raise ValueError("Jira bulk status response must be an array of objects")
        return [
            JiraStatusDefinition.from_api_response(status).to_simplified_dict()
            for status in response
        ]

    def get_status_workflow_usages(
        self, status_id: str, *, max_results: int = 50
    ) -> dict[str, Any]:
        """Collect the workflows that use one status."""
        return self._get_status_usages(
            status_id, "workflowUsages", "workflows", max_results=max_results
        )

    def get_status_project_usages(
        self, status_id: str, *, max_results: int = 50
    ) -> dict[str, Any]:
        """Collect the projects that use one status."""
        return self._get_status_usages(
            status_id, "projectUsages", "projects", max_results=max_results
        )

    def map_statuses(
        self,
        *,
        status_ids: list[str] | None = None,
        project_id: str | None = None,
        include_global_statuses: bool = True,
        search_string: str | None = None,
        status_category: str | None = None,
        max_results: int = 50,
        include_project_usages: bool = True,
    ) -> dict[str, Any]:
        """Return status inventory joined to workflow and project usage IDs."""
        self._require_status_cloud()
        if status_ids is not None:
            statuses = self.get_statuses_by_ids(status_ids)
        else:
            inventory = self.list_statuses(
                project_id=project_id,
                include_global_statuses=include_global_statuses,
                search_string=search_string,
                status_category=status_category,
                max_results=max_results,
            )
            statuses = inventory.get("values", [])

        if not isinstance(statuses, list) or any(
            not isinstance(status, dict) for status in statuses
        ):
            raise ValueError("Status inventory must contain an array of objects")

        statuses = sorted(statuses, key=lambda status: str(status.get("id", "")))
        status_ids_result: list[str] = []
        workflows_by_status: dict[str, list[str]] = {}
        projects_by_status: dict[str, list[str]] = {}
        normalized_statuses: list[dict[str, Any]] = []

        for status in statuses:
            raw_status_id = status.get("id")
            if raw_status_id is None or not str(raw_status_id).strip():
                raise ValueError("Every status in a map must have an id")
            status_id = str(raw_status_id)
            if status_id in workflows_by_status:
                raise ValueError(f"Duplicate status id in inventory: {status_id}")
            status_ids_result.append(status_id)
            normalized_statuses.append(status)

            workflow_usage = self.get_status_workflow_usages(
                status_id, max_results=max_results
            )
            workflows_by_status[status_id] = self._usage_ids(
                workflow_usage, "workflows", "workflow"
            )
            if include_project_usages:
                project_usage = self.get_status_project_usages(
                    status_id, max_results=max_results
                )
                projects_by_status[status_id] = self._usage_ids(
                    project_usage, "projects", "project"
                )

        result = {
            "status_ids": status_ids_result,
            "statuses": normalized_statuses,
            "workflows_by_status": workflows_by_status,
        }
        if include_project_usages:
            result["projects_by_status"] = projects_by_status
        return result

    def _get_status_usages(
        self,
        status_id: str,
        resource_name: str,
        collection_key: str,
        *,
        max_results: int,
    ) -> dict[str, Any]:
        """Aggregate one cursor-paginated status usage resource."""
        self._require_status_cloud()
        normalized_status_id = self._normalize_status_ids([status_id])[0]
        if max_results < 1:
            raise ValueError("max_results must be positive")

        params: dict[str, Any] = {"maxResults": max_results}
        values: list[dict[str, Any]] = []
        result: dict[str, Any] | None = None
        seen_tokens: set[str] = set()

        while True:
            response = self._get_api3(
                f"statuses/{path_segment(normalized_status_id)}/{resource_name}",
                params,
            )
            if not isinstance(response, dict):
                raise ValueError("Jira status usage response must be an object")
            collection = response.get(collection_key)
            if not isinstance(collection, dict):
                raise ValueError(
                    f"Jira status usage response must contain {collection_key}"
                )
            page_values = collection.get("values", [])
            if not isinstance(page_values, list) or any(
                not isinstance(value, dict) for value in page_values
            ):
                raise ValueError(
                    f"Jira status usage {collection_key}.values must be an array"
                    " of objects"
                )
            if result is None:
                result = dict(response)
                result[collection_key] = dict(collection)
            values.extend(page_values)
            next_token = collection.get("nextPageToken")
            if not next_token:
                break
            next_token = str(next_token)
            if next_token in seen_tokens:
                raise ValueError("Jira status usage returned a repeated page token")
            seen_tokens.add(next_token)
            params = {"maxResults": max_results, "nextPageToken": next_token}

        if result is None:
            raise ValueError("Jira status usage returned no pages")
        result["statusId"] = normalized_status_id
        result[collection_key]["values"] = values
        result[collection_key].pop("nextPageToken", None)
        return result

    @staticmethod
    def _usage_ids(
        usage: dict[str, Any], collection_key: str, item_name: str
    ) -> list[str]:
        """Extract and sort exact IDs from an official usage response."""
        collection = usage.get(collection_key)
        if not isinstance(collection, dict):
            raise ValueError(f"Status usage response is missing {collection_key}")
        values = collection.get("values", [])
        if not isinstance(values, list):
            raise ValueError(f"Status usage {collection_key}.values must be an array")
        ids: list[str] = []
        for value in values:
            if not isinstance(value, dict) or value.get("id") is None:
                raise ValueError(f"Status usage contains an {item_name} without an id")
            ids.append(str(value["id"]))
        return sorted(set(ids))

    def _require_status_cloud(self) -> None:
        """Reject status administration on unsupported Jira deployments."""
        if not self.config.is_cloud:
            raise ValueError("Status administration currently supports Jira Cloud only")

    @staticmethod
    def _normalize_status_ids(status_ids: list[str]) -> list[str]:
        """Validate and normalize status identifiers without changing their value."""
        if not status_ids:
            raise ValueError("status_ids must contain at least one ID")
        normalized = [str(status_id).strip() for status_id in status_ids]
        if any(not status_id for status_id in normalized):
            raise ValueError("status_ids cannot contain empty IDs")
        return list(dict.fromkeys(normalized))

    @staticmethod
    def _query_params_from_next_page(next_page: str) -> dict[str, Any]:
        """Extract query parameters from Jira's status search continuation URL."""
        parsed_query = parse_qs(urlparse(next_page).query)
        if not parsed_query:
            raise ValueError(
                "Jira status search nextPage did not contain query parameters"
            )
        return {
            key: query_values[-1]
            for key, query_values in parsed_query.items()
            if query_values
        }
