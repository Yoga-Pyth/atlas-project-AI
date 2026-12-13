import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";

export default function TicketsPage() {
  return (
    <section aria-labelledby="tickets-heading" className="space-y-6">
      <div>
        <p className="atlas-eyebrow">Support operations</p>
        <h2 className="mt-1 text-2xl font-bold text-gray-900" id="tickets-heading">
          Tickets
        </h2>
      </div>
      <Card title="Recent activity">
        <ul className="divide-y divide-gray-200">
          <li className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center">
            <div>
              <h2 className="font-semibold text-gray-900">Ticket AT-1001</h2>
              <p className="text-sm text-gray-700">Login issue reported by user</p>
            </div>
            <Badge variant="warning">In progress</Badge>
          </li>
          <li className="flex flex-col justify-between gap-3 py-4 sm:flex-row sm:items-center">
            <div>
              <h2 className="font-semibold text-gray-900">Ticket AT-1002</h2>
              <p className="text-sm text-gray-700">Document upload issue</p>
            </div>
            <Badge variant="success">Completed</Badge>
          </li>
        </ul>
      </Card>
    </section>
  );
}
