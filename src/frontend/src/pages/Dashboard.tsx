import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";

export default function Dashboard() {
  return (
    <div className="space-y-8">
      <section aria-labelledby="dashboard-heading">
        <h2
          className="text-3xl font-bold text-gray-900"
          id="dashboard-heading"
        >
          Welcome to Atlas Copilot
        </h2>
        <p className="mt-2 text-gray-700">
          Your AI-powered workspace for tickets, documents and answers.
        </p>
      </section>

      <section
        aria-label="Workspace statistics"
        className="grid grid-cols-1 gap-5 md:grid-cols-3"
      >
        <Card title="Total tickets">
          <p className="text-3xl font-bold text-blue-800">120</p>
          <Badge variant="info">Active workspace</Badge>
        </Card>
        <Card title="Documents">
          <p className="text-3xl font-bold text-green-800">45</p>
          <Badge variant="success">Available</Badge>
        </Card>
        <Card title="AI answers">
          <p className="text-3xl font-bold text-purple-800">86</p>
          <Badge variant="warning">Generated</Badge>
        </Card>
      </section>

      <section aria-labelledby="recent-activity-heading">
        <Card title="Recent activity">
          <p id="recent-activity-heading" className="text-gray-700">
            Review ticket activity, browse connected documents, or ask Atlas
            Copilot for a streamed answer.
          </p>
        </Card>
      </section>
    </div>
  );
}
