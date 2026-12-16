import { Workspace } from '@/layout/AppLayout';
import { ChatPanel } from './ChatPanel';
import { TranscriptPanel } from './TranscriptPanel';

/** 졸업요건 `/graduation`: 왼쪽 44% 이수 내역, 오른쪽 56% 채팅 (README 3.6, 12.4). */
export default function GraduationPage() {
  return (
    <Workspace className="!max-w-[1280px]">
      <div className="grid items-start gap-4 xl:grid-cols-[minmax(0,44fr)_minmax(0,56fr)]">
        <TranscriptPanel />
        <div className="xl:sticky xl:top-20 xl:h-[calc(100vh-6rem)]">
          <ChatPanel />
        </div>
      </div>
    </Workspace>
  );
}
