import React from 'react';
import { Button, Card, Modal } from '@heroui/react';
import { AlertTriangle } from 'lucide-react';

export default function LiveModeModal({ open, activeBroker = 'DHAN', onClose, onConfirm }) {
  const brokerDesc =
    activeBroker === 'ANGELONE'
      ? 'Real NFO orders will be sent to Angel One SmartAPI'
      : 'Real NSE_FNO orders will be sent to DhanHQ';

  return (
    <Modal.Backdrop
      isOpen={open}
      onOpenChange={(isOpen) => !isOpen && onClose()}
      variant="blur"
    >
      <Modal.Container size="md">
        <Modal.Dialog className="border border-rose-500/40">
          <Modal.CloseTrigger />
          <Modal.Header>
            <Modal.Icon className="bg-rose-500/20 text-rose-400">
              <AlertTriangle className="h-5 w-5" />
            </Modal.Icon>
            <Modal.Heading>Enable LIVE Execution?</Modal.Heading>
            <p className="text-xs text-muted">{brokerDesc}</p>
          </Modal.Header>

          <Modal.Body>
            <Card variant="secondary" className="border border-white/10">
              <Card.Content className="flex flex-col gap-2 p-3.5 text-xs text-muted">
                <p>
                  • Capital per trade:{' '}
                  <strong className="text-foreground">₹15,000 – ₹24,500</strong> (Max 1 active trade)
                </p>
                <p>
                  • Risk controls: <strong className="text-rose-400">-10% Hard SL</strong>,{' '}
                  <strong className="text-emerald-400">+10%–+15% Target</strong>,{' '}
                  <strong className="text-amber-400">2L Daily Halt</strong>
                </p>
                <p>
                  • Schedule:{' '}
                  <strong className="text-foreground">09:30 AM – 02:55 PM IST</strong> scan,{' '}
                  <strong className="text-amber-400">03:12 PM IST</strong> auto square-off
                </p>
              </Card.Content>
            </Card>
          </Modal.Body>

          <Modal.Footer>
            <Button variant="outline" onPress={onClose} className="font-bold">
              Stay in PAPER
            </Button>
            <Button variant="danger" onPress={onConfirm} className="font-extrabold">
              Switch to LIVE
            </Button>
          </Modal.Footer>
        </Modal.Dialog>
      </Modal.Container>
    </Modal.Backdrop>
  );
}
