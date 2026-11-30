// Deadlines are calendar dates in UTC, independent of the runner timezone.
function formatDue(value) {
  const date = new Date(value);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`;
}
module.exports = { formatDue };
