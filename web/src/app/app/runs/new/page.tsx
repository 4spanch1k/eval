import { VapiEvaluateForm } from "@/components/vapi-evaluate-form";
import { PageHeader } from "@/components/ui";

export default function NewRunPage() {
  return <div className="page-stack"><PageHeader title="New Test Run" description="Evaluate an existing completed voice call."/><VapiEvaluateForm/></div>;
}
