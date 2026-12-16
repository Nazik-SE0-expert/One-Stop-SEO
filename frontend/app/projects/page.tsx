import { redirect } from "next/navigation";

/** /projects on its own has no page: the project list lives on the dashboard. */
export default function ProjectsIndex() {
  redirect("/dashboard");
}
