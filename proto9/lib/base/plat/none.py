# none.py: the backend of a family that has none here: it gives the reason, and every other function of it raises NotHere.


class Backend:
    def __init__(self, family, why, names, error):
        self.family, self.why, self.names, self.error = family, why, tuple(names), error
        self.cap = self.names[0] if len(self.names) == 1 else family

    def caps(self):
        return dict.fromkeys(self.names, self.why)

    def why_not(self, *args, **kwargs):
        return self.why

    def __getattr__(self, name):
        if name.startswith('__'):      # inspect, copy and mock ask for these
            raise AttributeError(name)

        def not_here(*args, **kwargs):
            raise self.error(self.cap, self.why)
        return not_here
