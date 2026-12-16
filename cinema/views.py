from django.shortcuts import render


def home(request):
    movies = ["Interstellar", "Inception", "Oppenheimer"]
    context = {
        "movies": movies
    }
    return render(request, "cinema/home.html", context)