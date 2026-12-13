
import { useState } from "react";

import { Button } from "../components/ui/Button";
import { Badge } from "../components/ui/Badge";
import { Card } from "../components/ui/Card";
import { Modal } from "../components/ui/Modal";
import { EmptyState } from "../components/ui/EmptyState";
import { ChatPanel } from "../components/chat/ChatPanel";

export default function Dashboard() {
  const [isModalOpen, setIsModalOpen] = useState(false);

  return (
    <div className="space-y-8">

      {/* Welcome Section */}
      <section>
        <h1 className="text-3xl font-bold text-gray-900">
          Welcome to Atlas Copilot
        </h1>

        <p className="mt-2 text-gray-500">
          Your AI-powered workspace for tickets, documents and answers.
        </p>
      </section>

      {/* Statistics */}
      <section className="grid grid-cols-1 gap-5 md:grid-cols-3">

        <Card title="Total Tickets">
          <p className="text-3xl font-bold text-blue-600">
            120
          </p>

          <Badge variant="info">Active workspace</Badge>
        </Card>

        <Card title="Documents">
          <p className="text-3xl font-bold text-green-600">
            45
          </p>

          <Badge variant="success">Available</Badge>
        </Card>

        <Card title="AI Answers">
          <p className="text-3xl font-bold text-purple-600">
            86
          </p>

          <Badge variant="warning">Generated</Badge>
        </Card>

      </section>

      {/* Ticket Section */}
      <section id="tickets">
        <Card title="Recent Activity">

          <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">

            <div>
              <h3 className="font-semibold text-gray-800">
                Ticket #AT-1001
              </h3>

              <p className="text-sm text-gray-500">
                Login issue reported by user
              </p>
            </div>

            <Badge variant="warning">
              In Progress
            </Badge>

          </div>

          <div className="mt-5 border-t pt-5">

            <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">

              <div>
                <h3 className="font-semibold text-gray-800">
                  Ticket #AT-1002
                </h3>

                <p className="text-sm text-gray-500">
                  Document upload issue
                </p>
              </div>

              <Badge variant="success">
                Completed
              </Badge>

            </div>

          </div>

        </Card>
      </section>

      {/* AI Assistant */}
      <ChatPanel />

      {/* Empty State */}
      <section id="documents">

        <Card title="Documents Overview">

          <EmptyState
            title="No documents connected"
            description="Connect your documents to start using Atlas Copilot."
            action={
              <Button
                variant="outline"
                onClick={() => setIsModalOpen(true)}
              >
                Learn More
              </Button>
            }
          />

        </Card>

      </section>

      {/* Modal */}
      <Modal
        isOpen={isModalOpen}
        title="Atlas Copilot"
        onClose={() => setIsModalOpen(false)}
      >
        <p className="mb-5 text-gray-600">
          Atlas Copilot helps you manage tickets, process documents
          and generate AI-powered answers.
        </p>

        <Button onClick={() => setIsModalOpen(false)}>
          Got it
        </Button>

      </Modal>
    </div>
  );
}
