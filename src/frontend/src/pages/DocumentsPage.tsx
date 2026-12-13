import { useState } from "react";

import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { Modal } from "../components/ui/Modal";

export default function DocumentsPage() {
  const [isModalOpen, setIsModalOpen] = useState(false);

  return (
    <section aria-labelledby="documents-heading" className="space-y-6">
      <div>
        <p className="atlas-eyebrow">Knowledge sources</p>
        <h2
          className="mt-1 text-2xl font-bold text-gray-900"
          id="documents-heading"
        >
          Documents
        </h2>
      </div>
      <Card title="Documents overview">
        <EmptyState
          title="No documents connected"
          description="Connect your documents to start using Atlas Copilot."
          action={
            <Button variant="outline" onClick={() => setIsModalOpen(true)}>
              Learn more
            </Button>
          }
        />
      </Card>
      <Modal
        isOpen={isModalOpen}
        title="Atlas Copilot"
        onClose={() => setIsModalOpen(false)}
      >
        <p className="mb-5 text-gray-700">
          Atlas Copilot helps you manage tickets, process documents and generate
          AI-powered answers.
        </p>
        <Button onClick={() => setIsModalOpen(false)}>Got it</Button>
      </Modal>
    </section>
  );
}
