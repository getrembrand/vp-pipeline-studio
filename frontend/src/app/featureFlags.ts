// The training-data screen is not part of the editor's shot workflow, so it is left out of
// the menu by default. Set VITE_SHOW_TRAINING_DATA=true to list it again. The page itself
// stays reachable at /dataset either way.
export const showTrainingData = import.meta.env.VITE_SHOW_TRAINING_DATA === "true";
