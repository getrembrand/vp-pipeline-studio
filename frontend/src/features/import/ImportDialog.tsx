import { FolderOpen, FolderSearch } from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  useInspectFolder,
  useLoadFolder,
  useSampleFolder,
} from "@/api/queries";
import { Button } from "@/components/ui";
import { pluralise } from "@/lib/format";
import { toast } from "@/lib/toastStore";

import { CheckMark } from "./CheckMark";
import styles from "./import.module.css";

/**
 * Opens a shot folder in two steps: check what it holds, then put it on the timeline.
 * The folder is read by the backend, so the user gives its path on that machine.
 */
export function ImportDialog({ onClose }: { onClose: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const navigate = useNavigate();
  const { data: sample } = useSampleFolder();
  const inspect = useInspectFolder();
  const load = useLoadFolder();
  const [path, setPath] = useState("");

  useEffect(() => dialog.current?.showModal(), []);

  const preview =
    inspect.data?.path && !inspect.isPending ? inspect.data : undefined;
  const ready = preview?.shots.filter((shot) => shot.ready).length ?? 0;

  const check = (folder: string) => {
    setPath(folder);
    inspect.mutate(folder.trim());
  };
  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (path.trim()) check(path);
  };
  const open = () =>
    preview &&
    load.mutate(preview.path, {
      onSuccess: (loaded) => {
        toast.success(
          `${pluralise(loaded.shots.length, "shot")} opened from ${loaded.name}.`,
        );
        navigate("/timeline");
        onClose();
      },
    });

  return (
    <dialog ref={dialog} className={styles.dialog} onClose={onClose}>
      <h2>Open a shot folder</h2>
      <p className={styles.lead}>
        Give the folder that holds <span className="mono">shots/</span>. The app
        finds each shot's plate, matte, camera track and previews by their
        sub-folders. No files are copied or uploaded.
      </p>

      <form className={styles.pathRow} onSubmit={onSubmit}>
        <input
          className={styles.path}
          value={path}
          onChange={(event) => setPath(event.target.value)}
          placeholder="/path/to/demo_package"
          aria-label="Folder path on the machine that runs the backend"
          spellCheck={false}
          autoFocus
        />
        <Button type="submit" disabled={!path.trim() || inspect.isPending}>
          <FolderSearch size={14} /> Check folder
        </Button>
      </form>
      {sample?.path && (
        <button
          type="button"
          className={styles.sample}
          onClick={() => check(sample.path ?? "")}
        >
          Try the sample folder (test clips and placeholders, with gaps on
          purpose)
        </button>
      )}

      {preview && (
        <>
          <h3>
            {preview.name}
            <span className={styles.muted}>
              {ready} of {pluralise(preview.shots.length, "shot")} ready to send
              · {preview.fps} fps
            </span>
          </h3>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Shot</th>
                {preview.shots[0]?.checks.map((item) => (
                  <th key={item.key}>{item.label}</th>
                ))}
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {preview.shots.map((shot) => (
                <tr key={shot.clip_id}>
                  <td className="mono">{shot.clip_name}</td>
                  {shot.checks.map((item) => (
                    <td key={item.key}>
                      <CheckMark check={item} />
                    </td>
                  ))}
                  <td className={shot.ready ? styles.ok : styles.missing}>
                    {shot.ready ? "Ready" : "Needs a fix"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {preview.notes.map((note) => (
            <p key={note} className={styles.note} data-sim-note>
              {note}
            </p>
          ))}
          {ready < preview.shots.length && (
            <p className={styles.muted}>
              Shots that need a fix still open. They cannot be sent until the
              gap is filled, and a missing take can be picked on the timeline.
            </p>
          )}
        </>
      )}

      <div className={styles.actions}>
        <span className={styles.muted}>
          Opening replaces the timeline and clears all jobs.
        </span>
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button
          variant="primary"
          onClick={open}
          disabled={!preview || load.isPending}
        >
          <FolderOpen size={14} /> Open on timeline
        </Button>
      </div>
    </dialog>
  );
}
