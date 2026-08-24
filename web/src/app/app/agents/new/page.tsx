import Link from "next/link";
import { PageHeader } from "@/components/ui";

export default function NewAgentPage() {
  return <div className="page-stack narrow-page"><PageHeader title="Add Agent" description="Preview the identity and runtime instructions required for an agent."/><form className="setup-form"><fieldset><legend>Identity</legend><label>Agent name<input placeholder="Demo Store Agent"/></label><label>Version<input placeholder="v1"/></label><label className="full">Role<input placeholder="AI operator for an online store"/></label></fieldset><fieldset><legend>Instructions</legend><label className="full">System prompt<textarea rows={5}/></label><label className="full">Business rules<textarea rows={5}/></label><label className="full">Knowledge base<textarea rows={5}/></label></fieldset><footer><span>Preview only. Saving requires API and persistence.</span><div><Link className="button" href="/app/agents">Cancel</Link><button className="button button-primary" disabled type="button">Save Agent · Requires API</button></div></footer></form></div>;
}
