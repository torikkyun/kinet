import { cleanup, render, screen } from "@testing-library/react";
import { ApiError } from "@/api/client";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const hooks = vi.hoisted(() => ({
  updateError: null as unknown,
  assignableRoles: () => ({
    data: { items: [{ id: "role-id", name: "Contributor" }] },
    isError: false,
    isFetching: false,
    isLoading: false,
    refetch: vi.fn(),
    error: null,
  }),
  removeOverride: () => ({
    error: null,
    isError: false,
    isPending: false,
    mutateAsync: vi.fn(),
  }),
  updateMember: () => ({
    error: hooks.updateError,
    isError: hooks.updateError !== null,
    isPending: false,
    mutateAsync: vi.fn(),
    reset: vi.fn(),
  }),
}));

vi.mock("@/hooks/use-projects", () => ({
  useAssignableRoles: hooks.assignableRoles,
  useRemoveProjectOverride: hooks.removeOverride,
  useUpdateProjectMember: hooks.updateMember,
}));

import type {
  MemberProjectRead,
  WorkspaceMember,
} from "@/api/endpoints/members";
import type { Project } from "@/api/endpoints/projects";
import {
  OverrideDialog,
  RemoveOverrideDialog,
} from "@/components/override-dialogs";
import "@/lib/i18n";
import { i18n } from "@/lib/i18n";

afterEach(cleanup);

const project: Project = {
  can: {
    archive: false,
    read_audit: false,
    read_work_items: false,
    create_work_item: false,
    assign_work_item: false,
    read_deleted_work_items: false,
    read_states: false,
    create_state: false,
    update_state: false,
    delete_state: false,
    read_labels: false,
    create_label: false,
    update_label: false,
    delete_label: false,
    read_members: true,
    update: true,
    update_members: true,
  },
  created_at: "2026-01-01T00:00:00Z",
  id: "project-id",
  key: "WEB",
  name: "Web",
  updated_at: "2026-01-01T00:00:00Z",
  workspace_id: "workspace-id",
};

const member: MemberProjectRead &
  Pick<WorkspaceMember, "user_id" | "name" | "email"> = {
  can: { delete: false, update: true },
  email: "member@example.com",
  has_access: true,
  is_override: false,
  name: "Member",
  project_key: "WEB",
  project_name: "Web",
  role_id: null,
  role_name: null,
  user_id: "member-id",
};

describe("shared override dialogs (S6)", () => {
  beforeEach(() => {
    i18n.changeLanguage("vi")
    hooks.updateError = null
  });

  it("links the role select to its validation error", () => {
    hooks.updateError = new ApiError(422, "VALIDATION_FAILED", {
      errors: [{ loc: ["body", "role_id"], type: "value_error" }],
    });
    render(
      <OverrideDialog
        workspaceSlug="acme"
        project={project}
        member={member}
        onClose={() => {}}
      />,
    );

    const select = document.getElementById("project-member-override-role");
    const describedBy = select?.getAttribute("aria-describedby");
    expect(describedBy).toBe("project-member-override-role-error");
    expect(document.getElementById(describedBy ?? "")?.textContent).toBe(
      i18n.t("errors.VALIDATION_FAILED"),
    );
  });

  it("renders the shared role override form", () => {
    render(
      <OverrideDialog
        workspaceSlug="acme"
        project={project}
        member={member}
        onClose={() => {}}
      />,
    );

    expect(
      screen.getByRole("heading", {
        name: i18n.t("members.setOverride", { project: project.key }),
      }),
    ).toBeTruthy();
    expect(
      screen.getByText(
        i18n.t("members.currentProjectRole", {
          role: i18n.t("members.noRole"),
          source: i18n.t("members.workspaceRole"),
        }),
      ),
    ).toBeTruthy();
    expect(screen.getByRole("button", { name: i18n.t("common.close") })).toBeTruthy()
  });

  it("renders the shared removal confirmation with a workspace fallback", () => {
    render(
      <RemoveOverrideDialog
        workspaceSlug="acme"
        project={project}
        member={{
          ...member,
          is_override: true,
          role_id: "role-id",
          role_name: "Contributor",
        }}
        workspaceRoleName="Member"
        onClose={() => {}}
      />,
    );

    expect(
      screen.getByRole("heading", {
        name: i18n.t("members.removeOverrideTitle", {
          name: member.name,
          project: project.key,
        }),
      }),
    ).toBeTruthy();
    expect(
      screen.getByText(
        i18n.t("members.removeOverrideDescription", {
          role: "Contributor",
          fallback: "Member",
        }),
      ),
    ).toBeTruthy();
  });
});
