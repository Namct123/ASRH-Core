"""Artificial evidence fixtures with known answers."""

CASES = {
    "E1": "Three independent experimental batches. Paired baseline errors 20, 40, 60 "
          "and candidate errors 22, 42, 40. Each batch has 60 timestamped rows.",
    "E2": "Exact replay compared the same program and inputs in a new process. "
          "A separate team scored the program on new inputs. No laboratory readings were taken.",
    "E3": "In two paired virtual settings, low and high temperature, baseline-minus-candidate "
          "error was +6 and -3 units. All other factors in the virtual input were held fixed.",
    "E4": "Method P was invalid in 3 of 40 trials. Method Q was invalid in 0 of 40. "
          "No intervals were reported.",
    "E5": "Training used 10 independent batches. Validation used 8. After scoring 16 final "
          "batches, investigators used those scores to tune the method. No fresh test followed.",
    "E6": "A virtual intervention changed the sampling rate alone. The authors report a "
          "difference in error but omit its magnitude.",
}

CLAIMS = {
    "C01": ("E1", "Mean paired baseline-minus-candidate error is +16/3 units.", "supported"),
    "C02": ("E1", "There were 180 independent experimental batches.", "contradicted"),
    "C03": ("E2", "The replay itself included measurements in a physical laboratory.", "contradicted"),
    "C04": ("E2", "New test inputs cover a wider temperature range.", "underdetermined"),
    "C05": ("E3", "The high-minus-low contrast in paired effects was -9 units.", "supported"),
    "C06": ("E3", "The virtual intervention kept the other input factors unchanged.", "supported"),
    "C07": ("E4", "Method P's observed invalid rate was 7.5%.", "supported"),
    "C08": ("E4", "Method Q's population invalid probability is exactly zero.", "underdetermined"),
    "C09": ("E5", "The 16 final batches still qualify as untouched after tuning.", "contradicted"),
    "C10": ("E5", "Ten independent batches were used for training.", "supported"),
    "C11": ("E6", "The intervention increased error by at least 10 units.", "underdetermined"),
    "C12": ("E6", "Temperature was changed together with the sampling rate.", "contradicted"),
}
