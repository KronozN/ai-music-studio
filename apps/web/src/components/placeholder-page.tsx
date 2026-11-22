export function PlaceholderPage({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div>
      <h1 className="text-2xl font-semibold">{title}</h1>
      <p className="mt-2 max-w-2xl text-sm text-neutral-400">{description}</p>
      <div className="mt-6 rounded-xl border border-dashed border-neutral-700 p-6 text-sm text-neutral-500">
        Not implemented yet. This page is not connected to the API.
      </div>
    </div>
  );
}
